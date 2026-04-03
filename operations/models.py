from decimal import Decimal
from django.db import models
from django.utils import timezone


class TimeStampedModel(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


FLIGHT_TYPE_CHOICES = (
    ('DOMESTIC', 'Domestic'),
    ('INTERNATIONAL', 'International'),
)

SCHEDULE_STATUS_CHOICES = (
    ('SCHEDULED', 'Scheduled'),
    ('DELAYED', 'Delayed'),
    ('CANCELLED', 'Cancelled'),
    ('COMPLETED', 'Completed'),
)

BOOKING_STATUS_CHOICES = (
    ('HELD', 'Held'),
    ('PENDING', 'Pending'),
    ('CONFIRMED', 'Confirmed'),
    ('CANCELLED', 'Cancelled'),
    ('COMPLETED', 'Completed'),
)

PAYMENT_METHOD_CHOICES = (
    ('CREDIT', 'Agent Credit'),
    ('CARD', 'Card Payment'),
)

PAYMENT_STATUS_CHOICES = (
    ('PENDING', 'Pending'),
    ('PAID', 'Paid'),
    ('FAILED', 'Failed'),
    ('REFUNDED', 'Refunded'),
)

FLIGHT_CLASS_CHOICES = (
    ('ECONOMY', 'Economy'),
    ('PREMIUM', 'Premium Economy'),
    ('BUSINESS', 'Business'),
)


class Airport(TimeStampedModel):
    code = models.CharField(max_length=10, unique=True)
    name = models.CharField(max_length=255)
    city = models.CharField(max_length=100)
    country = models.CharField(max_length=100)

    class Meta:
        ordering = ['code']

    def __str__(self):
        return f"{self.code} - {self.city}"


class Flight(TimeStampedModel):
    flight_number = models.CharField(max_length=20, unique=True)
    flight_name = models.CharField(max_length=100, blank=True, null=True, help_text="e.g. Emirates Express")
    origin = models.ForeignKey(Airport, on_delete=models.CASCADE, related_name='departing_flights')
    destination = models.ForeignKey(Airport, on_delete=models.CASCADE, related_name='arriving_flights')
    
    # Economy acts as the default
    base_price = models.DecimalField(max_digits=12, decimal_places=2, verbose_name="Economy Price")
    total_seats = models.PositiveIntegerField(default=0, verbose_name="Total Economy Seats")
    available_seats = models.PositiveIntegerField(default=0, verbose_name="Available Economy Seats")
    
    # Premium Economy
    premium_price = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0.00'), verbose_name="Premium Economy Price")
    total_premium_seats = models.PositiveIntegerField(default=0)
    available_premium_seats = models.PositiveIntegerField(default=0)
    
    # Business
    business_price = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0.00'), verbose_name="Business Class Price")
    total_business_seats = models.PositiveIntegerField(default=0)
    available_business_seats = models.PositiveIntegerField(default=0)
    
    flight_type = models.CharField(max_length=20, choices=FLIGHT_TYPE_CHOICES, default='DOMESTIC')
    active_status = models.BooleanField(default=True)

    class Meta:
        ordering = ['flight_number']

    def __str__(self):
        name_part = f" - {self.flight_name}" if self.flight_name else ""
        return f"Flight {self.flight_number}{name_part} ({self.origin.code}-{self.destination.code}) | Seats: {self.available_seats}E/{self.available_premium_seats}P/{self.available_business_seats}B"


class FlightSchedule(TimeStampedModel):
    flight = models.ForeignKey(Flight, on_delete=models.CASCADE, related_name='schedules')
    departure_datetime = models.DateTimeField()
    arrival_datetime = models.DateTimeField()
    status = models.CharField(max_length=20, choices=SCHEDULE_STATUS_CHOICES, default='SCHEDULED')
    remarks = models.TextField(blank=True, null=True)
    revenue_recognized = models.BooleanField(default=False)

    class Meta:
        ordering = ['-departure_datetime']

    def __str__(self):
        return f"{self.flight.flight_number} - {self.departure_datetime.strftime('%Y-%m-%d %H:%M')} (Seats: {self.flight.available_seats}E/{self.flight.available_premium_seats}P/{self.flight.available_business_seats}B)"

    @property
    def route_name(self):
        return f"{self.flight.origin.code} - {self.flight.destination.code}"


class Passenger(TimeStampedModel):
    first_name = models.CharField(max_length=100)
    last_name = models.CharField(max_length=100, blank=True, null=True)
    email = models.EmailField(blank=True, null=True)
    phone = models.CharField(max_length=20, blank=True, null=True)
    passport_or_id_no = models.CharField(max_length=100, blank=True, null=True)
    nationality = models.CharField(max_length=100, blank=True, null=True)

    class Meta:
        ordering = ['first_name', 'last_name']

    def __str__(self):
        return f"{self.first_name} {self.last_name or ''}".strip()


class Booking(TimeStampedModel):
    booking_reference = models.CharField(max_length=50, unique=True)
    agent = models.ForeignKey('accounts.AgentProfile', on_delete=models.CASCADE, related_name='bookings')
    schedule = models.ForeignKey(FlightSchedule, on_delete=models.CASCADE, related_name='bookings')
    flight_class = models.CharField(max_length=20, choices=FLIGHT_CLASS_CHOICES, default='ECONOMY')
    booking_status = models.CharField(max_length=20, choices=BOOKING_STATUS_CHOICES, default='PENDING')
    total_amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0.00'))
    baggage_charge = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0.00'))
    service_charge = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0.00'))
    payment_status = models.CharField(max_length=20, choices=PAYMENT_STATUS_CHOICES, default='PENDING')
    payment_method = models.CharField(max_length=20, choices=PAYMENT_METHOD_CHOICES)
    booked_at = models.DateTimeField(default=timezone.now)
    cancelled_at = models.DateTimeField(blank=True, null=True)
    cancellation_reason = models.TextField(blank=True, null=True)
    is_refundable = models.BooleanField(default=True)
    seats_count = models.PositiveIntegerField(default=1)
    stripe_session_id = models.CharField(max_length=255, blank=True, null=True)
    is_card_payment_pending = models.BooleanField(default=False)

    class Meta:
        ordering = ['-booked_at']

    def __str__(self):
        return self.booking_reference

    @property
    def is_completed_flight(self):
        return self.schedule.status == 'COMPLETED'


class BookingPassenger(TimeStampedModel):
    booking = models.ForeignKey(Booking, on_delete=models.CASCADE, related_name='booking_passengers')
    passenger = models.ForeignKey(Passenger, on_delete=models.CASCADE, related_name='passenger_bookings')
    seat_number = models.CharField(max_length=20, blank=True, null=True)
    fare_amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0.00'))

    class Meta:
        unique_together = ('booking', 'passenger')

    def __str__(self):
        return f"{self.booking.booking_reference} - {self.passenger}"


class BaggageCharge(TimeStampedModel):
    booking = models.ForeignKey(Booking, on_delete=models.CASCADE, related_name='baggage_entries')
    passenger = models.ForeignKey(Passenger, on_delete=models.SET_NULL, blank=True, null=True, related_name='baggage_entries')
    weight = models.DecimalField(max_digits=8, decimal_places=2, default=Decimal('0.00'))
    amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0.00'))
    cost_to_company = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0.00'))

    def __str__(self):
        return f"{self.booking.booking_reference} - {self.amount}"