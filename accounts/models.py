from decimal import Decimal
from django.db import models
from django.contrib.auth.models import User
from django.core.validators import MinValueValidator


class TimeStampedModel(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


ROLE_CHOICES = (
    ('ADMIN', 'Admin'),
    ('STAFF', 'Staff'),
    ('AGENT', 'Agent'),
)


class UserProfile(TimeStampedModel):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='user_profile')
    role = models.CharField(max_length=20, choices=ROLE_CHOICES)
    phone = models.CharField(max_length=20, blank=True, null=True)
    is_approved = models.BooleanField(default=True)
    is_blocked = models.BooleanField(default=False)

    class Meta:
        ordering = ['user__username']

    def __str__(self):
        return f"{self.user.username} - {self.role}"


class StaffProfile(TimeStampedModel):
    user_profile = models.OneToOneField(UserProfile, on_delete=models.CASCADE, related_name='staff_profile')
    employee_id = models.CharField(max_length=50, unique=True)
    department = models.CharField(max_length=100, blank=True, null=True)
    designation = models.CharField(max_length=100, blank=True, null=True)
    salary = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0.00'))
    joining_date = models.DateField(blank=True, null=True)
    active_status = models.BooleanField(default=True)

    class Meta:
        ordering = ['employee_id']

    def __str__(self):
        full_name = self.user_profile.user.get_full_name() or self.user_profile.user.username
        return f"{full_name} - Staff"


class AgentProfile(TimeStampedModel):
    user_profile = models.OneToOneField(UserProfile, on_delete=models.CASCADE, related_name='agent_profile')
    agency_name = models.CharField(max_length=255)
    agency_code = models.CharField(max_length=50, unique=True)
    contact_person = models.CharField(max_length=255, blank=True, null=True)
    address = models.TextField(blank=True, null=True)
    credit_limit = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0.00'))
    credit_used = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0.00'))
    commission_percent = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal('10.00'),
        validators=[MinValueValidator(Decimal('0.00'))]
    )
    approval_date = models.DateTimeField(blank=True, null=True)
    approved_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name='approved_agents'
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['agency_name']

    def __str__(self):
        return f"{self.agency_name} ({self.agency_code})"

    @property
    def available_credit(self):
        return self.credit_limit - self.credit_used

    @property
    def credit_usage_percent(self):
        if self.credit_limit == 0:
            return 0
        return (self.credit_used / self.credit_limit) * 100


class CreditAllocationHistory(TimeStampedModel):
    agent = models.ForeignKey(AgentProfile, on_delete=models.CASCADE, related_name='credit_allocations')
    amount_allocated = models.DecimalField(max_digits=12, decimal_places=2)
    previous_limit = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0.00'))
    new_limit = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0.00'))
    note = models.CharField(max_length=255, blank=True, null=True)
    allocated_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name='credit_allocations_done'
    )
    allocation_date = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-allocation_date']

    def __str__(self):
        return f"{self.agent.agency_name} - {self.amount_allocated}"