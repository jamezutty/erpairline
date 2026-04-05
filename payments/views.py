import random
from decimal import Decimal, InvalidOperation

import stripe
from django.conf import settings
from django.contrib import messages
from django.db import transaction
from django.db.models import Sum
from django.http import HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone

from accounts.decorators import role_required
from operations.models import Booking
from accounting.services import post_refund_financials, post_booking_financials
from notifications.services import create_notification

from .forms import RefundProcessForm
from .models import Invoice, Payment, Refund, AgentCreditPayment

stripe.api_key = settings.STRIPE_SECRET_KEY


def generate_invoice_number():
    return f"INV-{timezone.now().strftime('%Y%m%d%H%M%S')}-{random.randint(100, 999)}"


def generate_transaction_id(prefix='TXN'):
    return f"{prefix}-{timezone.now().strftime('%Y%m%d%H%M%S')}-{random.randint(1000, 9999)}"


@role_required(['ADMIN', 'STAFF'])
def invoice_list(request):
    invoices = Invoice.objects.select_related(
        'booking',
        'agent',
        'agent__user_profile__user'
    ).order_by('-issue_date', '-id')
    return render(request, 'payments/invoice_list.html', {'invoices': invoices})


@role_required(['ADMIN', 'STAFF'])
def payment_list(request):
    payments = Payment.objects.select_related(
        'booking',
        'invoice',
        'agent',
        'agent__user_profile__user'
    ).order_by('-payment_date', '-id')
    return render(request, 'payments/payment_list.html', {'payments': payments})


@role_required(['ADMIN', 'STAFF', 'AGENT'])
def refund_list(request):
    refunds = Refund.objects.select_related(
        'booking',
        'invoice',
        'payment',
        'booking__agent',
        'processed_by'
    ).order_by('-refund_date', '-id')

    if request.user.user_profile.role == 'AGENT':
        refunds = refunds.filter(booking__agent=request.user.user_profile.agent_profile)

    return render(request, 'payments/refund_list.html', {'refunds': refunds})


@role_required(['ADMIN', 'STAFF'])
@transaction.atomic
def process_refund(request, booking_id):
    booking = get_object_or_404(
        Booking.objects.select_related('agent', 'invoice').prefetch_related('payments', 'refunds'),
        id=booking_id
    )

    latest_payment = booking.payments.order_by('-payment_date').first()
    existing_refunded_total = booking.refunds.aggregate(total=Sum('refund_amount'))['total'] or Decimal('0.00')
    max_refundable = booking.total_amount - existing_refunded_total

    if max_refundable <= 0:
        messages.error(request, "This booking has already been fully refunded.")
        return redirect('payments:refund_list')

    form = RefundProcessForm(
        request.POST or None,
        initial={'refund_amount': max_refundable}
    )

    if request.method == 'POST' and form.is_valid():
        refund_amount = form.cleaned_data['refund_amount']
        refund_reason_input = form.cleaned_data['refund_reason']

        if refund_amount > max_refundable:
            messages.error(request, "Refund amount cannot exceed refundable balance.")
            return redirect('payments:process_refund', booking_id=booking.id)

        if booking.payment_method == 'CREDIT':
            booking.agent.credit_used -= refund_amount
            if booking.agent.credit_used < 0:
                booking.agent.credit_used = Decimal('0.00')
            booking.agent.save()
            refund_type = 'CREDIT_REVERSAL'
            transaction_id = generate_transaction_id('CRREF')
            refund_reason = (
                f"{refund_reason_input or 'Manual refund processed'}. "
                f"Refunded {refund_amount} back to agent credit. "
                f"Dummy credit transaction: {transaction_id}"
            )
        else:
            refund_type = 'CARD_REFUND_DEMO'
            transaction_id = generate_transaction_id('CARDREF')
            refund_reason = (
                f"{refund_reason_input or 'Manual refund processed'}. "
                f"Refunded {refund_amount} as card refund demo. "
                f"Dummy card transaction: {transaction_id}"
            )

        refund = Refund.objects.create(
            booking=booking,
            invoice=getattr(booking, 'invoice', None),
            payment=latest_payment,
            refund_amount=refund_amount,
            refund_reason=refund_reason,
            refund_type=refund_type,
            status='PROCESSED',
            transaction_id=transaction_id,
            processed_by=request.user,
            refund_date=timezone.now(),
        )

        post_refund_financials(refund, created_by=request.user)

        create_notification(
            user=booking.agent.user_profile.user,
            title='Refund Processed',
            message=f'Refund of {refund_amount} has been processed for booking {booking.booking_reference}.',
            notification_type='REFUND',
            related_object_type='Refund',
            related_object_id=refund.id,
        )

        total_refunded_after = booking.refunds.aggregate(total=Sum('refund_amount'))['total'] or Decimal('0.00')

        if latest_payment and total_refunded_after >= booking.total_amount:
            latest_payment.payment_status = 'REFUNDED'
            latest_payment.save()

        if hasattr(booking, 'invoice'):
            invoice = booking.invoice
            if total_refunded_after >= booking.total_amount:
                invoice.invoice_status = 'REFUNDED'
                invoice.due_amount = Decimal('0.00')
            invoice.save()

        if total_refunded_after >= booking.total_amount:
            booking.payment_status = 'REFUNDED'
            booking.booking_status = 'CANCELLED'
            booking.cancelled_at = booking.cancelled_at or timezone.now()
            booking.cancellation_reason = refund_reason
            booking.save()

        messages.success(request, f"Refund processed successfully for booking {booking.booking_reference}.")
        return redirect('payments:refund_list')

    return render(request, 'payments/process_refund.html', {
        'booking': booking,
        'form': form,
        'max_refundable': max_refundable,
        'latest_payment': latest_payment,
    })


@role_required(['ADMIN', 'STAFF', 'AGENT'])
@transaction.atomic
def create_booking_stripe_session(request, booking_id):
    booking = get_object_or_404(
        Booking.objects.select_related(
            'agent',
            'schedule',
            'schedule__flight',
            'schedule__flight__origin',
            'schedule__flight__destination'
        ),
        id=booking_id
    )

    if request.user.user_profile.role == 'AGENT' and booking.agent != request.user.user_profile.agent_profile:
        return HttpResponseBadRequest("Invalid booking access.")

    if booking.payment_method != 'CARD':
        return HttpResponseBadRequest("Stripe session allowed only for card payments.")

    if booking.payment_status == 'PAID':
        messages.info(request, "This booking is already paid.")
        return redirect('operations:booking_list')

    success_url = request.build_absolute_uri(reverse('payments:booking_payment_success', args=[booking.id]))
    cancel_url = request.build_absolute_uri(reverse('payments:booking_payment_cancel', args=[booking.id]))

    try:
        session = stripe.checkout.Session.create(
            payment_method_types=['card'],
            mode='payment',
            line_items=[
                {
                    'price_data': {
                        'currency': 'inr',
                        'product_data': {
                            'name': f"Flight Booking {booking.booking_reference}",
                            'description': f"{booking.schedule.flight.flight_number} | "
                                           f"{booking.schedule.flight.origin.code} - {booking.schedule.flight.destination.code}",
                        },
                        'unit_amount': int(booking.total_amount * 100),
                    },
                    'quantity': 1,
                }
            ],
            success_url=success_url,
            cancel_url=cancel_url,
            metadata={
                'booking_id': booking.id,
                'type': 'booking_payment',
            }
        )
    except stripe.error.StripeError as e:
        messages.error(request, f"Payment error: {e.user_message or str(e)}")
        return redirect('operations:booking_list')
    except Exception as e:
        messages.error(request, f"Server error: {str(e)}")
        return redirect('operations:booking_list')

    booking.stripe_session_id = session.id
    booking.is_card_payment_pending = True
    booking.save()

    return redirect(session.url, code=303)


@role_required(['ADMIN', 'STAFF', 'AGENT'])
@transaction.atomic
def booking_payment_success(request, booking_id):
    booking = get_object_or_404(
        Booking.objects.select_related('agent', 'schedule', 'schedule__flight'),
        id=booking_id
    )

    if not booking.stripe_session_id:
        messages.error(request, "No Stripe session found for this booking.")
        return redirect('operations:booking_list')

    session = stripe.checkout.Session.retrieve(booking.stripe_session_id)

    if session.payment_status != 'paid':
        messages.error(request, "Payment not completed.")
        return redirect('operations:booking_list')

    if booking.payment_status != 'PAID':
        booking.payment_status = 'PAID'
        booking.booking_status = 'CONFIRMED'
        booking.is_card_payment_pending = False
        booking.save()

        if not hasattr(booking, 'invoice'):
            Invoice.objects.create(
                invoice_number=generate_invoice_number(),
                booking=booking,
                agent=booking.agent,
                total_amount=booking.total_amount,
                due_amount=Decimal('0.00'),
                invoice_status='PAID',
                issue_date=timezone.now().date(),
                due_date=timezone.now().date(),
            )

        Payment.objects.create(
            booking=booking,
            invoice=booking.invoice,
            agent=booking.agent,
            amount=booking.total_amount,
            payment_method='CARD',
            payment_status='SUCCESS',
            transaction_id=session.payment_intent,
            payment_date=timezone.now(),
            paid_by=booking.agent.agency_name,
            remarks='Stripe booking payment success'
        )

        post_booking_financials(booking, created_by=request.user)

        flight = booking.schedule.flight
        if booking.flight_class == 'ECONOMY':
            if flight.available_seats > 0:
                flight.available_seats -= 1
        elif booking.flight_class == 'PREMIUM':
            if flight.available_premium_seats > 0:
                flight.available_premium_seats -= 1
        elif booking.flight_class == 'BUSINESS':
            if flight.available_business_seats > 0:
                flight.available_business_seats -= 1
        flight.save()

        create_notification(
            user=booking.agent.user_profile.user,
            title='Booking Payment Successful',
            message=f'Card payment successful for booking {booking.booking_reference}.',
            notification_type='BOOKING',
            related_object_type='Booking',
            related_object_id=booking.id,
        )

    messages.success(request, f"Payment successful for booking {booking.booking_reference}. You can now download the Ticket and Challan PDF.")
    return redirect('operations:booking_list')


@role_required(['ADMIN', 'STAFF', 'AGENT'])
@transaction.atomic
def booking_payment_cancel(request, booking_id):
    booking = get_object_or_404(Booking, id=booking_id)
    booking.is_card_payment_pending = False
    booking.payment_status = 'PENDING'
    booking.booking_status = 'PENDING'
    booking.save()
    messages.warning(request, f"Payment cancelled for booking {booking.booking_reference}.")
    return redirect('operations:booking_list')


@role_required(['AGENT'])
def agent_credit_payment_view(request):
    agent = request.user.user_profile.agent_profile
    return render(request, 'payments/agent_credit_payment.html', {
        'agent': agent,
        'credit_used': agent.credit_used,
        'available_credit': agent.available_credit,
        'credit_limit': agent.credit_limit,
        'stripe_publishable_key': settings.STRIPE_PUBLISHABLE_KEY,
    })


@role_required(['AGENT'])
@transaction.atomic
def create_credit_stripe_session(request):
    agent = request.user.user_profile.agent_profile

    try:
        amount = Decimal(request.POST.get('amount', '0')).quantize(Decimal('0.01'))
    except (InvalidOperation, TypeError):
        messages.error(request, "Invalid amount.")
        return redirect('payments:agent_credit_payment')

    if amount <= 0:
        messages.error(request, "Amount must be greater than zero.")
        return redirect('payments:agent_credit_payment')

    if amount < Decimal('42.00'):
        messages.error(request, "Amount must be at least ₹42.00 to process via Stripe.")
        return redirect('payments:agent_credit_payment')

    if amount > agent.credit_used:
        messages.error(request, "Amount cannot be greater than used credit.")
        return redirect('payments:agent_credit_payment')

    credit_payment = AgentCreditPayment.objects.create(
        agent=agent,
        amount=amount,
        payment_method='CARD',
        payment_status='PENDING',
        remarks='Agent credit repayment initiated'
    )

    success_url = request.build_absolute_uri(reverse('payments:credit_payment_success', args=[credit_payment.id]))
    cancel_url = request.build_absolute_uri(reverse('payments:credit_payment_cancel', args=[credit_payment.id]))

    session = stripe.checkout.Session.create(
        payment_method_types=['card'],
        mode='payment',
        line_items=[
            {
                'price_data': {
                    'currency': 'inr',
                    'product_data': {
                        'name': f"Credit Due Payment - {agent.agency_name}",
                        'description': "Repayment against used agent credit",
                    },
                    'unit_amount': int(amount * 100),
                },
                'quantity': 1,
            }
        ],
        success_url=success_url,
        cancel_url=cancel_url,
        metadata={
            'credit_payment_id': credit_payment.id,
            'type': 'credit_repayment',
        }
    )

    credit_payment.stripe_session_id = session.id
    credit_payment.save()

    return redirect(session.url, code=303)


@role_required(['AGENT'])
@transaction.atomic
def credit_payment_success(request, credit_payment_id):
    credit_payment = get_object_or_404(
        AgentCreditPayment.objects.select_related('agent'),
        id=credit_payment_id,
        agent=request.user.user_profile.agent_profile
    )

    if not credit_payment.stripe_session_id:
        messages.error(request, "No Stripe session found.")
        return redirect('payments:agent_credit_payment')

    session = stripe.checkout.Session.retrieve(credit_payment.stripe_session_id)

    if session.payment_status != 'paid':
        messages.error(request, "Credit payment not completed.")
        return redirect('payments:agent_credit_payment')

    if credit_payment.payment_status != 'SUCCESS':
        credit_payment.payment_status = 'SUCCESS'
        credit_payment.transaction_id = session.payment_intent
        credit_payment.paid_at = timezone.now()
        credit_payment.remarks = 'Stripe credit repayment success'
        credit_payment.save()

        agent = credit_payment.agent
        agent.credit_used -= credit_payment.amount
        if agent.credit_used < 0:
            agent.credit_used = Decimal('0.00')
        agent.save()

        create_notification(
            user=agent.user_profile.user,
            title='Credit Payment Successful',
            message=f'Credit repayment of {credit_payment.amount} was successful.',
            notification_type='CREDIT',
            related_object_type='AgentCreditPayment',
            related_object_id=credit_payment.id,
        )

    messages.success(request, f"Credit payment of ₹{credit_payment.amount} completed successfully. You can now download the Challan PDF.")
    return redirect('payments:agent_credit_payment_list')


@role_required(['AGENT'])
@transaction.atomic
def credit_payment_cancel(request, credit_payment_id):
    credit_payment = get_object_or_404(
        AgentCreditPayment.objects.select_related('agent'),
        id=credit_payment_id,
        agent=request.user.user_profile.agent_profile
    )
    credit_payment.payment_status = 'FAILED'
    credit_payment.remarks = 'Stripe credit repayment cancelled'
    credit_payment.save()
    messages.warning(request, "Credit payment was cancelled.")
    return redirect('payments:agent_credit_payment')


@role_required(['AGENT'])
def agent_credit_payment_list(request):
    agent = request.user.user_profile.agent_profile
    payments = agent.credit_payments.all().order_by('-created_at')
    total_paid = payments.filter(payment_status='SUCCESS').aggregate(total=Sum('amount'))['total'] or Decimal('0.00')

    return render(request, 'payments/agent_credit_payment_list.html', {
        'payments': payments,
        'agent': agent,
        'total_paid': total_paid,
    })