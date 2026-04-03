from decimal import Decimal
from django.db import transaction
from django.utils import timezone

from payments.models import Refund

from .models import (
    GLAccount,
    JournalEntry,
    JournalEntryLine,
    DeferredRevenue,
    RecognizedRevenue,
    AgentCommission,
)


def generate_entry_number():
    return f"JE-{timezone.now().strftime('%Y%m%d%H%M%S%f')}"


def get_gl_account(code, name=None, account_type=None):
    account = GLAccount.objects.filter(account_code=code).first()
    if account:
        return account

    if name and account_type:
        return GLAccount.objects.create(
            account_code=code,
            account_name=name,
            account_type=account_type,
            is_active=True
        )
    return None


def seed_default_gl_accounts():
    defaults = [
        ('CASH001', 'Cash / Bank', 'ASSET'),
        ('AR001', 'Agent Receivable', 'ASSET'),
        ('DEFREV001', 'Deferred Revenue', 'LIABILITY'),
        ('REV001', 'Flight Revenue', 'INCOME'),
        ('COMMEXP001', 'Commission Expense', 'EXPENSE'),
        ('COMMPAY001', 'Commission Payable', 'LIABILITY'),
        ('REFEXP001', 'Refund Expense', 'EXPENSE'),
        ('SAL001', 'Salary Expense', 'EXPENSE'),
        ('BAGEXP001', 'Baggage Handling Expense', 'EXPENSE'),
        ('MISCEXP001', 'Miscellaneous Expense', 'EXPENSE'),
    ]

    for code, name, account_type in defaults:
        GLAccount.objects.get_or_create(
            account_code=code,
            defaults={
                'account_name': name,
                'account_type': account_type,
                'is_active': True,
            }
        )


@transaction.atomic
def create_journal_entry(description, lines, created_by=None, reference_type=None, reference_id=None):
    entry = JournalEntry.objects.create(
        entry_number=generate_entry_number(),
        entry_date=timezone.now().date(),
        description=description,
        reference_type=reference_type,
        reference_id=reference_id,
        created_by=created_by,
    )

    for line in lines:
        JournalEntryLine.objects.create(
            journal_entry=entry,
            gl_account=line['account'],
            debit_amount=line.get('debit', Decimal('0.00')),
            credit_amount=line.get('credit', Decimal('0.00')),
            narration=line.get('narration', ''),
        )
    return entry


@transaction.atomic
def post_booking_financials(booking, created_by=None):
    if hasattr(booking, 'deferred_revenue'):
        return booking.deferred_revenue

    seed_default_gl_accounts()

    if booking.payment_method == 'CREDIT':
        debit_account = get_gl_account('AR001', 'Agent Receivable', 'ASSET')
    else:
        debit_account = get_gl_account('CASH001', 'Cash / Bank', 'ASSET')

    deferred_account = get_gl_account('DEFREV001', 'Deferred Revenue', 'LIABILITY')

    DeferredRevenue.objects.create(
        booking=booking,
        schedule=booking.schedule,
        agent=booking.agent,
        amount=booking.total_amount,
        recognized_amount=Decimal('0.00'),
        status='DEFERRED',
    )

    create_journal_entry(
        description=f"Deferred revenue posted for booking {booking.booking_reference}",
        created_by=created_by,
        reference_type='BOOKING',
        reference_id=booking.id,
        lines=[
            {
                'account': debit_account,
                'debit': booking.total_amount,
                'credit': Decimal('0.00'),
                'narration': f"Booking {booking.booking_reference}",
            },
            {
                'account': deferred_account,
                'debit': Decimal('0.00'),
                'credit': booking.total_amount,
                'narration': f"Booking {booking.booking_reference}",
            },
        ]
    )

    return booking.deferred_revenue


@transaction.atomic
def recognize_booking_revenue(booking, created_by=None):
    seed_default_gl_accounts()

    deferred = getattr(booking, 'deferred_revenue', None)
    if not deferred:
        return None

    if hasattr(booking, 'recognized_revenue'):
        return booking.recognized_revenue

    deferred_account = get_gl_account('DEFREV001', 'Deferred Revenue', 'LIABILITY')
    revenue_account = get_gl_account('REV001', 'Flight Revenue', 'INCOME')
    commission_expense_account = get_gl_account('COMMEXP001', 'Commission Expense', 'EXPENSE')
    commission_payable_account = get_gl_account('COMMPAY001', 'Commission Payable', 'LIABILITY')

    route_snapshot = f"{booking.schedule.flight.origin.code} - {booking.schedule.flight.destination.code}"

    recognized = RecognizedRevenue.objects.create(
        booking=booking,
        schedule=booking.schedule,
        agent=booking.agent,
        amount=booking.total_amount,
        recognition_date=timezone.now(),
        route_snapshot=route_snapshot,
        created_by=created_by,
    )

    deferred.recognized_amount = deferred.amount
    deferred.status = 'RECOGNIZED'
    deferred.recognized_at = timezone.now()
    deferred.save()

    create_journal_entry(
        description=f"Revenue recognized for booking {booking.booking_reference}",
        created_by=created_by,
        reference_type='REVENUE_RECOGNITION',
        reference_id=booking.id,
        lines=[
            {
                'account': deferred_account,
                'debit': booking.total_amount,
                'credit': Decimal('0.00'),
                'narration': f"Booking {booking.booking_reference}",
            },
            {
                'account': revenue_account,
                'debit': Decimal('0.00'),
                'credit': booking.total_amount,
                'narration': f"Booking {booking.booking_reference}",
            },
        ]
    )

    commission_percent = booking.agent.commission_percent or Decimal('0.00')
    commission_amount = (booking.total_amount * commission_percent) / Decimal('100.00')

    if not hasattr(booking, 'agent_commission'):
        AgentCommission.objects.create(
            booking=booking,
            agent=booking.agent,
            commission_percent=commission_percent,
            commission_amount=commission_amount,
            status='PENDING',
            calculated_on=timezone.now(),
            notes='Auto-created on revenue recognition',
        )

        if commission_amount > 0:
            create_journal_entry(
                description=f"Commission accrued for booking {booking.booking_reference}",
                created_by=created_by,
                reference_type='COMMISSION',
                reference_id=booking.id,
                lines=[
                    {
                        'account': commission_expense_account,
                        'debit': commission_amount,
                        'credit': Decimal('0.00'),
                        'narration': f"Commission for booking {booking.booking_reference}",
                    },
                    {
                        'account': commission_payable_account,
                        'debit': Decimal('0.00'),
                        'credit': commission_amount,
                        'narration': f"Commission for booking {booking.booking_reference}",
                    },
                ]
            )

    return recognized


@transaction.atomic
def post_expense_financials(expense_entry, created_by=None):
    seed_default_gl_accounts()

    cash_account = get_gl_account('CASH001', 'Cash / Bank', 'ASSET')

    category_name = (expense_entry.category.name or '').strip().lower()

    if 'salary' in category_name:
        expense_account = get_gl_account('SAL001', 'Salary Expense', 'EXPENSE')
    elif 'baggage' in category_name:
        expense_account = get_gl_account('BAGEXP001', 'Baggage Handling Expense', 'EXPENSE')
    else:
        expense_account = get_gl_account('MISCEXP001', 'Miscellaneous Expense', 'EXPENSE')

    create_journal_entry(
        description=f"Expense posted: {expense_entry.category.name}",
        created_by=created_by,
        reference_type='EXPENSE',
        reference_id=expense_entry.id,
        lines=[
            {
                'account': expense_account,
                'debit': expense_entry.amount,
                'credit': Decimal('0.00'),
                'narration': expense_entry.description or expense_entry.category.name,
            },
            {
                'account': cash_account,
                'debit': Decimal('0.00'),
                'credit': expense_entry.amount,
                'narration': expense_entry.description or expense_entry.category.name,
            },
        ]
    )


@transaction.atomic
def post_refund_financials(refund, created_by=None):
    seed_default_gl_accounts()

    booking = refund.booking

    if booking.payment_method == 'CREDIT':
        credit_account = get_gl_account('AR001', 'Agent Receivable', 'ASSET')
    else:
        credit_account = get_gl_account('CASH001', 'Cash / Bank', 'ASSET')

    deferred_account = get_gl_account('DEFREV001', 'Deferred Revenue', 'LIABILITY')
    refund_expense_account = get_gl_account('REFEXP001', 'Refund Expense', 'EXPENSE')
    commission_expense_account = get_gl_account('COMMEXP001', 'Commission Expense', 'EXPENSE')
    commission_payable_account = get_gl_account('COMMPAY001', 'Commission Payable', 'LIABILITY')

    deferred = getattr(booking, 'deferred_revenue', None)
    recognized = getattr(booking, 'recognized_revenue', None)
    commission = getattr(booking, 'agent_commission', None)

    if recognized:
        debit_account = refund_expense_account
        description = f"Refund posted after revenue recognition for booking {booking.booking_reference}"
    else:
        debit_account = deferred_account
        description = f"Deferred revenue reversed for booking {booking.booking_reference}"

    create_journal_entry(
        description=description,
        created_by=created_by,
        reference_type='REFUND',
        reference_id=refund.id,
        lines=[
            {
                'account': debit_account,
                'debit': refund.refund_amount,
                'credit': Decimal('0.00'),
                'narration': f"Refund for booking {booking.booking_reference}",
            },
            {
                'account': credit_account,
                'debit': Decimal('0.00'),
                'credit': refund.refund_amount,
                'narration': f"Refund for booking {booking.booking_reference}",
            },
        ]
    )

    if deferred and deferred.status != 'RECOGNIZED':
        deferred.amount = max(Decimal('0.00'), deferred.amount - refund.refund_amount)
        if deferred.amount == 0:
            deferred.status = 'CANCELLED'
        deferred.save()

    if commission and commission.status != 'REVERSED':
        ratio = Decimal('0.00')
        if booking.total_amount > 0:
            ratio = refund.refund_amount / booking.total_amount

        reversal_amount = (commission.commission_amount * ratio).quantize(Decimal('0.01'))

        if reversal_amount > 0:
            create_journal_entry(
                description=f"Commission reversal for booking {booking.booking_reference}",
                created_by=created_by,
                reference_type='COMMISSION_REVERSAL',
                reference_id=refund.id,
                lines=[
                    {
                        'account': commission_payable_account,
                        'debit': reversal_amount,
                        'credit': Decimal('0.00'),
                        'narration': f"Commission reversal for booking {booking.booking_reference}",
                    },
                    {
                        'account': commission_expense_account,
                        'debit': Decimal('0.00'),
                        'credit': reversal_amount,
                        'narration': f"Commission reversal for booking {booking.booking_reference}",
                    },
                ]
            )

            commission.commission_amount = max(Decimal('0.00'), commission.commission_amount - reversal_amount)
            if commission.commission_amount == 0:
                commission.status = 'REVERSED'
            commission.save()


@transaction.atomic
def mark_commission_paid_service(commission, created_by=None):
    seed_default_gl_accounts()

    if commission.status == 'PAID':
        return commission

    commission_payable_account = get_gl_account('COMMPAY001', 'Commission Payable', 'LIABILITY')
    cash_account = get_gl_account('CASH001', 'Cash / Bank', 'ASSET')

    create_journal_entry(
        description=f"Commission paid for booking {commission.booking.booking_reference}",
        created_by=created_by,
        reference_type='COMMISSION_PAYMENT',
        reference_id=commission.id,
        lines=[
            {
                'account': commission_payable_account,
                'debit': commission.commission_amount,
                'credit': Decimal('0.00'),
                'narration': f"Commission paid to {commission.agent.agency_name}",
            },
            {
                'account': cash_account,
                'debit': Decimal('0.00'),
                'credit': commission.commission_amount,
                'narration': f"Commission paid to {commission.agent.agency_name}",
            },
        ]
    )

    commission.status = 'PAID'
    commission.paid_on = timezone.now()
    commission.save()
    return commission