from decimal import Decimal
from django.db import models
from django.utils import timezone


class TimeStampedModel(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


INVOICE_STATUS_CHOICES = (
    ('UNPAID', 'Unpaid'),
    ('PARTIAL', 'Partial'),
    ('PAID', 'Paid'),
    ('CANCELLED', 'Cancelled'),
    ('REFUNDED', 'Refunded'),
)

PAYMENT_METHOD_CHOICES = (
    ('CREDIT', 'Agent Credit'),
    ('CARD', 'Card Payment'),
    ('CASH', 'Cash'),
    ('BANK', 'Bank Transfer'),
)

PAYMENT_STATUS_CHOICES = (
    ('PENDING', 'Pending'),
    ('SUCCESS', 'Success'),
    ('FAILED', 'Failed'),
    ('REFUNDED', 'Refunded'),
)

REFUND_TYPE_CHOICES = (
    ('FULL', 'Full Refund'),
    ('PARTIAL', 'Partial Refund'),
    ('CREDIT_REVERSAL', 'Credit Reversal'),
    ('CARD_REFUND_DEMO', 'Card Refund Demo'),
)

REFUND_STATUS_CHOICES = (
    ('PENDING', 'Pending'),
    ('PROCESSED', 'Processed'),
    ('FAILED', 'Failed'),
)


class Invoice(TimeStampedModel):
    invoice_number = models.CharField(max_length=50, unique=True)
    booking = models.OneToOneField('operations.Booking', on_delete=models.CASCADE, related_name='invoice')
    agent = models.ForeignKey('accounts.AgentProfile', on_delete=models.CASCADE, related_name='invoices')
    total_amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0.00'))
    due_amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0.00'))
    invoice_status = models.CharField(max_length=20, choices=INVOICE_STATUS_CHOICES, default='UNPAID')
    issue_date = models.DateField(default=timezone.now)
    due_date = models.DateField(blank=True, null=True)

    class Meta:
        ordering = ['-issue_date', '-id']

    def __str__(self):
        return self.invoice_number


class Payment(TimeStampedModel):
    booking = models.ForeignKey('operations.Booking', on_delete=models.CASCADE, related_name='payments')
    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, related_name='payments')
    agent = models.ForeignKey('accounts.AgentProfile', on_delete=models.CASCADE, related_name='payments')
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    payment_method = models.CharField(max_length=20, choices=PAYMENT_METHOD_CHOICES)
    payment_status = models.CharField(max_length=20, choices=PAYMENT_STATUS_CHOICES, default='PENDING')
    transaction_id = models.CharField(max_length=100, blank=True, null=True)
    payment_date = models.DateTimeField(default=timezone.now)
    paid_by = models.CharField(max_length=255, blank=True, null=True)
    remarks = models.TextField(blank=True, null=True)

    class Meta:
        ordering = ['-payment_date', '-id']

    def __str__(self):
        return f"{self.booking.booking_reference} - {self.amount}"


class Refund(TimeStampedModel):
    booking = models.ForeignKey('operations.Booking', on_delete=models.CASCADE, related_name='refunds')
    invoice = models.ForeignKey(Invoice, on_delete=models.SET_NULL, null=True, blank=True, related_name='refunds')
    payment = models.ForeignKey(Payment, on_delete=models.SET_NULL, null=True, blank=True, related_name='refunds')
    refund_amount = models.DecimalField(max_digits=12, decimal_places=2)
    refund_reason = models.CharField(max_length=255, blank=True, null=True)
    refund_type = models.CharField(max_length=30, choices=REFUND_TYPE_CHOICES, default='FULL')
    status = models.CharField(max_length=20, choices=REFUND_STATUS_CHOICES, default='PROCESSED')
    transaction_id = models.CharField(max_length=100, blank=True, null=True)
    processed_by = models.ForeignKey(
        'auth.User',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='processed_refunds'
    )
    refund_date = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ['-refund_date', '-id']

    def __str__(self):
        return f"{self.booking.booking_reference} - Refund {self.refund_amount}"


class AgentCreditPayment(TimeStampedModel):
    agent = models.ForeignKey('accounts.AgentProfile', on_delete=models.CASCADE, related_name='credit_payments')
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    payment_method = models.CharField(max_length=20, default='CARD')
    payment_status = models.CharField(max_length=20, default='PENDING')
    transaction_id = models.CharField(max_length=255, blank=True, null=True)
    stripe_session_id = models.CharField(max_length=255, blank=True, null=True)
    paid_at = models.DateTimeField(blank=True, null=True)
    remarks = models.TextField(blank=True, null=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.agent.agency_name} - {self.amount}"