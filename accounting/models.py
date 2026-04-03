from decimal import Decimal
from django.db import models
from django.core.validators import MinValueValidator
from django.utils import timezone


class TimeStampedModel(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


ACCOUNT_TYPE_CHOICES = (
    ('ASSET', 'Asset'),
    ('LIABILITY', 'Liability'),
    ('EQUITY', 'Equity'),
    ('INCOME', 'Income'),
    ('EXPENSE', 'Expense'),
)

DEFERRED_STATUS_CHOICES = (
    ('DEFERRED', 'Deferred'),
    ('PARTIALLY_RECOGNIZED', 'Partially Recognized'),
    ('RECOGNIZED', 'Recognized'),
    ('CANCELLED', 'Cancelled'),
)

COMMISSION_STATUS_CHOICES = (
    ('PENDING', 'Pending'),
    ('APPROVED', 'Approved'),
    ('PAID', 'Paid'),
    ('REVERSED', 'Reversed'),
)


class GLAccount(TimeStampedModel):
    account_code = models.CharField(max_length=20, unique=True)
    account_name = models.CharField(max_length=255)
    account_type = models.CharField(max_length=20, choices=ACCOUNT_TYPE_CHOICES)
    parent_account = models.ForeignKey(
        'self',
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name='child_accounts'
    )
    description = models.TextField(blank=True, null=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['account_code']

    def __str__(self):
        return f"{self.account_code} - {self.account_name}"


class JournalEntry(TimeStampedModel):
    entry_number = models.CharField(max_length=50, unique=True)
    entry_date = models.DateField(default=timezone.now)
    description = models.CharField(max_length=255)
    reference_type = models.CharField(max_length=50, blank=True, null=True)
    reference_id = models.PositiveIntegerField(blank=True, null=True)
    created_by = models.ForeignKey(
        'auth.User',
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name='journal_entries'
    )

    class Meta:
        ordering = ['-entry_date', '-id']

    def __str__(self):
        return self.entry_number

    @property
    def total_debit(self):
        return sum(line.debit_amount for line in self.lines.all())

    @property
    def total_credit(self):
        return sum(line.credit_amount for line in self.lines.all())


class JournalEntryLine(TimeStampedModel):
    journal_entry = models.ForeignKey(JournalEntry, on_delete=models.CASCADE, related_name='lines')
    gl_account = models.ForeignKey(GLAccount, on_delete=models.CASCADE, related_name='journal_lines')
    debit_amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0.00'))
    credit_amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0.00'))
    narration = models.CharField(max_length=255, blank=True, null=True)

    def __str__(self):
        return f"{self.journal_entry.entry_number} - {self.gl_account.account_name}"


class DeferredRevenue(TimeStampedModel):
    booking = models.OneToOneField('operations.Booking', on_delete=models.CASCADE, related_name='deferred_revenue')
    schedule = models.ForeignKey('operations.FlightSchedule', on_delete=models.CASCADE, related_name='deferred_revenues')
    agent = models.ForeignKey('accounts.AgentProfile', on_delete=models.CASCADE, related_name='deferred_revenues')
    amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0.00'))
    recognized_amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0.00'))
    status = models.CharField(max_length=30, choices=DEFERRED_STATUS_CHOICES, default='DEFERRED')
    recognized_at = models.DateTimeField(blank=True, null=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.booking.booking_reference} - {self.status}"

    @property
    def remaining_amount(self):
        return self.amount - self.recognized_amount


class RecognizedRevenue(TimeStampedModel):
    booking = models.OneToOneField('operations.Booking', on_delete=models.CASCADE, related_name='recognized_revenue')
    schedule = models.ForeignKey('operations.FlightSchedule', on_delete=models.CASCADE, related_name='recognized_revenues')
    agent = models.ForeignKey('accounts.AgentProfile', on_delete=models.CASCADE, related_name='recognized_revenues')
    amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0.00'))
    recognition_date = models.DateTimeField(default=timezone.now)
    route_snapshot = models.CharField(max_length=255, blank=True, null=True)
    created_by = models.ForeignKey(
        'auth.User',
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name='recognized_revenue_created'
    )

    class Meta:
        ordering = ['-recognition_date']

    def __str__(self):
        return f"{self.booking.booking_reference} - {self.amount}"


class AgentCommission(TimeStampedModel):
    booking = models.OneToOneField('operations.Booking', on_delete=models.CASCADE, related_name='agent_commission')
    agent = models.ForeignKey('accounts.AgentProfile', on_delete=models.CASCADE, related_name='commissions')
    commission_percent = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal('0.00'),
        validators=[MinValueValidator(Decimal('0.00'))]
    )
    commission_amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0.00'))
    status = models.CharField(max_length=20, choices=COMMISSION_STATUS_CHOICES, default='PENDING')
    calculated_on = models.DateTimeField(default=timezone.now)
    paid_on = models.DateTimeField(blank=True, null=True)
    notes = models.TextField(blank=True, null=True)

    class Meta:
        ordering = ['-calculated_on']

    def __str__(self):
        return f"{self.agent.agency_name} - {self.commission_amount}"


class ExpenseCategory(TimeStampedModel):
    name = models.CharField(max_length=100, unique=True)
    description = models.TextField(blank=True, null=True)
    active = models.BooleanField(default=True)

    class Meta:
        ordering = ['name']
        verbose_name_plural = 'Expense Categories'

    def __str__(self):
        return self.name


class ExpenseEntry(TimeStampedModel):
    category = models.ForeignKey(ExpenseCategory, on_delete=models.CASCADE, related_name='expenses')
    schedule = models.ForeignKey(
        'operations.FlightSchedule',
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name='expenses'
    )
    route = models.CharField(max_length=255, blank=True, null=True)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    expense_date = models.DateField(default=timezone.now)
    description = models.TextField(blank=True, null=True)
    entered_by = models.ForeignKey(
        'auth.User',
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name='entered_expenses'
    )

    class Meta:
        ordering = ['-expense_date', '-id']

    def __str__(self):
        return f"{self.category.name} - {self.amount}"


class RevenueRecognitionRule(TimeStampedModel):
    rule_name = models.CharField(max_length=100, unique=True)
    trigger_event = models.CharField(max_length=100, default='FLIGHT_COMPLETED')
    active = models.BooleanField(default=True)

    def __str__(self):
        return self.rule_name