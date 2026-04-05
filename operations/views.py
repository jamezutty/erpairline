import random
from decimal import Decimal

from django.contrib import messages
from django.contrib.auth.models import User
from django.db import transaction
from django.shortcuts import render, redirect, get_object_or_404
from django.utils import timezone

from accounts.decorators import role_required
from accounts.models import AgentProfile
from notifications.services import create_notification

from payments.models import Invoice, Payment, Refund
from payments.views import generate_invoice_number, generate_transaction_id

from accounting.services import (
    post_booking_financials,
    recognize_booking_revenue,
    post_refund_financials,
)

from .forms import (
    AirportForm,
    FlightForm,
    FlightScheduleForm,
    PassengerForm,
    BookingCreateForm,
)
from .models import (
    Airport,
    Flight,
    FlightSchedule,
    Passenger,
    Booking,
    BookingPassenger,
    BaggageCharge,
)


def _generate_booking_reference():
    return f"BK{timezone.now().strftime('%Y%m%d%H%M%S')}{random.randint(100, 999)}"


@role_required(['ADMIN', 'STAFF'])
def airport_list(request):
    airports = Airport.objects.all().order_by('code')
    return render(request, 'operations/airport_list.html', {'airports': airports})


@role_required(['ADMIN', 'STAFF'])
def create_airport(request):
    form = AirportForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, "Airport created successfully.")
        return redirect('operations:airport_list')
    return render(request, 'operations/create_airport.html', {'form': form})


@role_required(['ADMIN', 'STAFF'])
def flight_list(request):
    flights = Flight.objects.select_related('origin', 'destination').all().order_by('flight_number')
    return render(request, 'operations/flight_list.html', {'flights': flights})


@role_required(['ADMIN', 'STAFF'])
def create_flight(request):
    form = FlightForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, "Flight created successfully.")
        return redirect('operations:flight_list')
    return render(request, 'operations/create_flight.html', {'form': form})


@role_required(['ADMIN', 'STAFF'])
def schedule_list(request):
    schedules = FlightSchedule.objects.select_related(
        'flight', 'flight__origin', 'flight__destination'
    ).all().order_by('-departure_datetime')
    return render(request, 'operations/schedule_list.html', {'schedules': schedules})


@role_required(['ADMIN', 'STAFF'])
def create_schedule(request):
    form = FlightScheduleForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, "Flight schedule created successfully.")
        return redirect('operations:schedule_list')
    return render(request, 'operations/create_schedule.html', {'form': form})


@role_required(['ADMIN', 'STAFF', 'AGENT'])
def passenger_list(request):
    passengers = Passenger.objects.all().order_by('first_name', 'last_name')
    return render(request, 'operations/passenger_list.html', {'passengers': passengers})


@role_required(['ADMIN', 'STAFF', 'AGENT'])
def create_passenger(request):
    form = PassengerForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, "Passenger created successfully.")
        return redirect('operations:passenger_list')
    return render(request, 'operations/create_passenger.html', {'form': form})


@role_required(['ADMIN', 'STAFF', 'AGENT'])
def booking_list(request):
    profile = request.user.user_profile

    bookings = Booking.objects.select_related(
        'agent',
        'agent__user_profile__user',
        'schedule',
        'schedule__flight',
        'schedule__flight__origin',
        'schedule__flight__destination',
    ).prefetch_related('booking_passengers__passenger').order_by('-booked_at')

    if profile.role == 'AGENT':
        bookings = bookings.filter(agent=request.user.user_profile.agent_profile)

    return render(request, 'operations/booking_list.html', {'bookings': bookings})


@role_required(['ADMIN', 'STAFF', 'AGENT'])
@transaction.atomic
def create_booking(request):
    form = BookingCreateForm(request.POST or None)

    if request.method == 'POST' and form.is_valid():
        schedule = form.cleaned_data['schedule']
        passenger = form.cleaned_data['passenger']
        seat_number = form.cleaned_data['seat_number']
        baggage_charge = form.cleaned_data.get('baggage_charge') or Decimal('0.00')
        baggage_weight = form.cleaned_data.get('baggage_weight') or Decimal('0.00')
        service_charge = form.cleaned_data.get('service_charge') or Decimal('0.00')
        payment_method = form.cleaned_data['payment_method']
        flight_class = form.cleaned_data['flight_class']

        # We assume validation in the form already checks this, but extra safety:
        if flight_class == 'ECONOMY' and schedule.flight.available_seats < 1:
            messages.error(request, "No economy seats available.")
            return redirect('operations:create_booking')
        elif flight_class == 'PREMIUM' and schedule.flight.available_premium_seats < 1:
            messages.error(request, "No premium economy seats available.")
            return redirect('operations:create_booking')
        elif flight_class == 'BUSINESS' and schedule.flight.available_business_seats < 1:
            messages.error(request, "No business seats available.")
            return redirect('operations:create_booking')

        if request.user.user_profile.role == 'AGENT':
            agent = request.user.user_profile.agent_profile
        else:
            agents = AgentProfile.objects.filter(user_profile__is_approved=True, is_active=True)
            if not agents.exists():
                messages.error(request, "No active approved agent available.")
                return redirect('operations:create_booking')
            agent = agents.first()

        base_fare = schedule.flight.base_price
        if flight_class == 'PREMIUM':
            base_fare = schedule.flight.premium_price
        elif flight_class == 'BUSINESS':
            base_fare = schedule.flight.business_price

        total_amount = base_fare + baggage_charge + service_charge

        booking_status = 'CONFIRMED'
        payment_status = 'PAID'

        if payment_method == 'CARD':
            booking_status = 'PENDING'
            payment_status = 'PENDING'

        if payment_method == 'CREDIT':
            if agent.available_credit < total_amount:
                messages.error(request, "Insufficient agent credit.")
                return redirect('operations:create_booking')
            agent.credit_used += total_amount
            agent.save()

        booking = Booking.objects.create(
            booking_reference=_generate_booking_reference(),
            agent=agent,
            schedule=schedule,
            flight_class=flight_class,
            booking_status=booking_status,
            total_amount=total_amount,
            baggage_charge=baggage_charge,
            service_charge=service_charge,
            payment_status=payment_status,
            payment_method=payment_method,
            booked_at=timezone.now(),
            seats_count=1,
            is_card_payment_pending=(payment_method == 'CARD'),
        )

        BookingPassenger.objects.create(
            booking=booking,
            passenger=passenger,
            seat_number=seat_number,
            fare_amount=base_fare
        )

        if baggage_charge > 0:
            BaggageCharge.objects.create(
                booking=booking,
                passenger=passenger,
                weight=baggage_weight,
                amount=baggage_charge,
                cost_to_company=Decimal('0.00')
            )

        if payment_method == 'CREDIT':
            Invoice.objects.create(
                invoice_number=generate_invoice_number(),
                booking=booking,
                agent=agent,
                total_amount=total_amount,
                due_amount=Decimal('0.00'),
                invoice_status='PAID',
                issue_date=timezone.now().date(),
                due_date=timezone.now().date(),
            )

            Payment.objects.create(
                booking=booking,
                invoice=booking.invoice,
                agent=agent,
                amount=total_amount,
                payment_method='CREDIT',
                payment_status='SUCCESS',
                transaction_id=generate_transaction_id('PAY'),
                payment_date=timezone.now(),
                paid_by=agent.agency_name,
                remarks='Booking paid using agent credit'
            )

            post_booking_financials(booking, created_by=request.user)

            if booking.flight_class == 'ECONOMY':
                schedule.flight.available_seats -= 1
            elif booking.flight_class == 'PREMIUM':
                schedule.flight.available_premium_seats -= 1
            elif booking.flight_class == 'BUSINESS':
                schedule.flight.available_business_seats -= 1
            schedule.flight.save()

            create_notification(
                user=agent.user_profile.user,
                title='Booking Confirmed',
                message=f'Booking {booking.booking_reference} has been created successfully.',
                notification_type='BOOKING',
                related_object_type='Booking',
                related_object_id=booking.id,
            )

            messages.success(request, f"Booking created successfully. Ref: {booking.booking_reference}. You can now download the Ticket and Challan PDF.")
            return redirect('operations:booking_list')

        messages.info(request, "Booking created. Proceed to Stripe payment.")
        return redirect('payments:create_booking_stripe_session', booking_id=booking.id)


    return render(request, 'operations/create_booking.html', {'form': form})


@role_required(['ADMIN', 'STAFF'])
@transaction.atomic
def mark_schedule_completed(request, schedule_id):
    schedule = get_object_or_404(
        FlightSchedule.objects.select_related('flight', 'flight__origin', 'flight__destination'),
        id=schedule_id
    )

    if schedule.status == 'COMPLETED':
        messages.info(request, "This flight is already marked as completed.")
        return redirect('operations:schedule_list')

    if schedule.status == 'CANCELLED':
        messages.error(request, "Cancelled flight cannot be marked as completed.")
        return redirect('operations:schedule_list')

    schedule.status = 'COMPLETED'
    schedule.save()

    confirmed_bookings = schedule.bookings.filter(booking_status='CONFIRMED').select_related('agent')

    for booking in confirmed_bookings:
        booking.booking_status = 'COMPLETED'
        booking.save()
        recognize_booking_revenue(booking, created_by=request.user)

        create_notification(
            user=booking.agent.user_profile.user,
            title='Flight Completed',
            message=f'Flight {booking.schedule.flight.flight_number} has been marked completed and revenue recognized.',
            notification_type='FLIGHT',
            related_object_type='FlightSchedule',
            related_object_id=schedule.id,
        )

    schedule.revenue_recognized = True
    schedule.save()

    messages.success(request, f"{schedule.flight.flight_number} marked as completed and revenue recognized.")
    return redirect('operations:schedule_list')


@role_required(['ADMIN', 'STAFF'])
@transaction.atomic
def cancel_schedule(request, schedule_id):
    schedule = get_object_or_404(
        FlightSchedule.objects.select_related('flight'),
        id=schedule_id
    )

    if schedule.status == 'COMPLETED':
        messages.error(request, "Completed flight cannot be cancelled.")
        return redirect('operations:schedule_list')

    if schedule.status == 'CANCELLED':
        messages.info(request, "This schedule is already cancelled.")
        return redirect('operations:schedule_list')

    schedule.status = 'CANCELLED'
    schedule.save()

    bookings = schedule.bookings.filter(
        booking_status__in=['PENDING', 'CONFIRMED']
    ).select_related('agent').prefetch_related('payments', 'refunds')

    for booking in bookings:
        booking.booking_status = 'CANCELLED'
        booking.cancelled_at = timezone.now()
        booking.payment_status = 'REFUNDED'
        booking.save()

        latest_payment = booking.payments.order_by('-payment_date').first()

        if booking.payment_method == 'CREDIT':
            booking.agent.credit_used -= booking.total_amount
            if booking.agent.credit_used < 0:
                booking.agent.credit_used = Decimal('0.00')
            booking.agent.save()
            refund_type = 'CREDIT_REVERSAL'
            refund_txn = generate_transaction_id('CRREF')
            refund_reason = (
                f"Flight cancelled by admin/staff. Full amount {booking.total_amount} restored to agent credit. "
                f"Dummy credit transaction: {refund_txn}"
            )
        else:
            refund_type = 'CARD_REFUND_DEMO'
            refund_txn = generate_transaction_id('CARDREF')
            refund_reason = (
                f"Flight cancelled by admin/staff. Full refund {booking.total_amount} processed as card refund demo. "
                f"Dummy card transaction: {refund_txn}"
            )

        booking.cancellation_reason = refund_reason
        booking.save()

        refund = Refund.objects.create(
            booking=booking,
            invoice=getattr(booking, 'invoice', None),
            payment=latest_payment,
            refund_amount=booking.total_amount,
            refund_reason=refund_reason,
            refund_type=refund_type,
            status='PROCESSED',
            transaction_id=refund_txn,
            processed_by=request.user,
            refund_date=timezone.now(),
        )

        post_refund_financials(refund, created_by=request.user)

        if latest_payment:
            latest_payment.payment_status = 'REFUNDED'
            latest_payment.save()

        if hasattr(booking, 'invoice'):
            booking.invoice.invoice_status = 'REFUNDED'
            booking.invoice.due_amount = Decimal('0.00')
            booking.invoice.save()

        flight = booking.schedule.flight
        if booking.flight_class == 'ECONOMY':
            if flight.available_seats < flight.total_seats:
                flight.available_seats += booking.seats_count
                if flight.available_seats > flight.total_seats:
                    flight.available_seats = flight.total_seats
        elif booking.flight_class == 'PREMIUM':
            if flight.available_premium_seats < flight.total_premium_seats:
                flight.available_premium_seats += booking.seats_count
                if flight.available_premium_seats > flight.total_premium_seats:
                    flight.available_premium_seats = flight.total_premium_seats
        elif booking.flight_class == 'BUSINESS':
            if flight.available_business_seats < flight.total_business_seats:
                flight.available_business_seats += booking.seats_count
                if flight.available_business_seats > flight.total_business_seats:
                    flight.available_business_seats = flight.total_business_seats
        flight.save()

        create_notification(
            user=booking.agent.user_profile.user,
            title='Flight Cancelled',
            message=f'Flight {schedule.flight.flight_number} was cancelled. Booking {booking.booking_reference} cancelled and refund processed.',
            notification_type='FLIGHT',
            related_object_type='FlightSchedule',
            related_object_id=schedule.id,
        )

    messages.warning(request, f"Flight {schedule.flight.flight_number} cancelled successfully.")
    return redirect('operations:schedule_list')


@role_required(['ADMIN', 'STAFF', 'AGENT'])
@transaction.atomic
def cancel_booking(request, booking_id):
    booking = get_object_or_404(
        Booking.objects.select_related('agent', 'schedule', 'schedule__flight'),
        id=booking_id
    )

    role = request.user.user_profile.role

    if role == 'AGENT' and booking.agent != request.user.user_profile.agent_profile:
        messages.error(request, "You cannot cancel this booking.")
        return redirect('operations:booking_list')

    if booking.booking_status == 'CANCELLED':
        messages.info(request, "Booking already cancelled.")
        return redirect('operations:booking_list')

    if booking.booking_status == 'COMPLETED':
        messages.error(request, "Completed booking cannot be cancelled.")
        return redirect('operations:booking_list')

    original_amount = booking.total_amount
    cancellation_fee = Decimal('0.00')
    refund_amount = booking.total_amount

    if role == 'AGENT':
        cancellation_fee = (booking.total_amount * Decimal('0.05')).quantize(Decimal('0.01'))
        refund_amount = (booking.total_amount - cancellation_fee).quantize(Decimal('0.01'))

    booking.booking_status = 'CANCELLED'
    booking.cancelled_at = timezone.now()
    booking.payment_status = 'REFUNDED'
    booking.save()

    latest_payment = booking.payments.order_by('-payment_date').first()

    if booking.payment_method == 'CREDIT':
        booking.agent.credit_used -= refund_amount
        if booking.agent.credit_used < 0:
            booking.agent.credit_used = Decimal('0.00')
        booking.agent.save()
        refund_type = 'CREDIT_REVERSAL'
        refund_txn = generate_transaction_id('CRREF')

        if role == 'AGENT':
            refund_reason = (
                f"Agent cancelled booking. 5% fee reduced ({cancellation_fee}). "
                f"Refunded {refund_amount} back to agent credit. "
                f"Dummy credit transaction: {refund_txn}"
            )
        else:
            refund_reason = (
                f"Cancelled by admin/staff. Full amount {refund_amount} restored to agent credit. "
                f"Dummy credit transaction: {refund_txn}"
            )
    else:
        refund_type = 'CARD_REFUND_DEMO'
        refund_txn = generate_transaction_id('CARDREF')

        if role == 'AGENT':
            refund_reason = (
                f"Agent cancelled booking. 5% fee reduced ({cancellation_fee}). "
                f"Refunded {refund_amount} as card refund demo. "
                f"Dummy card transaction: {refund_txn}"
            )
        else:
            refund_reason = (
                f"Cancelled by admin/staff. Full refund {refund_amount} processed as card refund demo. "
                f"Dummy card transaction: {refund_txn}"
            )

    booking.cancellation_reason = refund_reason
    booking.save()

    refund = Refund.objects.create(
        booking=booking,
        invoice=getattr(booking, 'invoice', None),
        payment=latest_payment,
        refund_amount=refund_amount,
        refund_reason=refund_reason,
        refund_type=refund_type,
        status='PROCESSED',
        transaction_id=refund_txn,
        processed_by=request.user,
        refund_date=timezone.now(),
    )

    post_refund_financials(refund, created_by=request.user)

    if latest_payment:
        latest_payment.payment_status = 'REFUNDED'
        latest_payment.save()

    if hasattr(booking, 'invoice'):
        booking.invoice.invoice_status = 'REFUNDED'
        booking.invoice.due_amount = Decimal('0.00')
        booking.invoice.save()

    flight = booking.schedule.flight
    if booking.flight_class == 'ECONOMY':
        if flight.available_seats < flight.total_seats:
            flight.available_seats += booking.seats_count
            if flight.available_seats > flight.total_seats:
                flight.available_seats = flight.total_seats
    elif booking.flight_class == 'PREMIUM':
        if flight.available_premium_seats < flight.total_premium_seats:
            flight.available_premium_seats += booking.seats_count
            if flight.available_premium_seats > flight.total_premium_seats:
                flight.available_premium_seats = flight.total_premium_seats
    elif booking.flight_class == 'BUSINESS':
        if flight.available_business_seats < flight.total_business_seats:
            flight.available_business_seats += booking.seats_count
            if flight.available_business_seats > flight.total_business_seats:
                flight.available_business_seats = flight.total_business_seats
    flight.save()

    # ── Notify the agent about their own cancellation
    create_notification(
        user=booking.agent.user_profile.user,
        title='Booking Cancelled',
        message=(
            f"Booking {booking.booking_reference} cancelled. "
            f"Original: {original_amount}, Refund: {refund_amount}, Fee: {cancellation_fee}."
        ),
        notification_type='BOOKING',
        related_object_type='Booking',
        related_object_id=booking.id,
    )

    # ── If an AGENT cancelled, also notify all ADMIN users
    if role == 'AGENT':
        admin_users = User.objects.filter(
            user_profile__role='ADMIN',
            user_profile__is_blocked=False,
        )
        for admin_user in admin_users:
            create_notification(
                user=admin_user,
                title='⚠️ Agent Cancelled a Booking',
                message=(
                    f"Agency '{booking.agent.agency_name}' cancelled booking "
                    f"{booking.booking_reference} for flight "
                    f"{booking.schedule.flight.flight_number} "
                    f"({booking.schedule.flight.origin.code} → {booking.schedule.flight.destination.code}). "
                    f"Refund: {refund_amount} | Cancellation fee charged: {cancellation_fee}."
                ),
                notification_type='BOOKING',
                related_object_type='Booking',
                related_object_id=booking.id,
            )

    # ── Show a clear message with fee breakdown
    if role == 'AGENT' and cancellation_fee > 0:
        if booking.payment_method == 'CREDIT':
            messages.success(
                request,
                f"Booking {booking.booking_reference} cancelled. "
                f"Original: ₹{original_amount} | "
                f"5% Cancellation Fee: ₹{cancellation_fee} | "
                f"Credit Returned: ₹{refund_amount}"
            )
        else:
            messages.success(
                request,
                f"Booking {booking.booking_reference} cancelled. "
                f"Original: ₹{original_amount} | "
                f"5% Cancellation Fee: ₹{cancellation_fee} | "
                f"Refund Processed: ₹{refund_amount}"
            )
    else:
        messages.success(request, f"Booking {booking.booking_reference} cancelled. Full refund of ₹{refund_amount} processed.")
    return redirect('operations:booking_list')