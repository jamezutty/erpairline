from decimal import Decimal
from django import forms
from django.core.exceptions import ValidationError

from .models import (
    Airport,
    Flight,
    FlightSchedule,
    Passenger,
    Booking,
)


class AirportForm(forms.ModelForm):
    class Meta:
        model = Airport
        fields = ['code', 'name', 'city', 'country']
        widgets = {
            'code': forms.TextInput(attrs={'class': 'form-control'}),
            'name': forms.TextInput(attrs={'class': 'form-control'}),
            'city': forms.TextInput(attrs={'class': 'form-control'}),
            'country': forms.TextInput(attrs={'class': 'form-control'}),
        }


class FlightForm(forms.ModelForm):
    class Meta:
        model = Flight
        fields = [
            'flight_number',
            'flight_name',
            'origin',
            'destination',
            'base_price',
            'total_seats',
            'available_seats',
            'premium_price',
            'total_premium_seats',
            'available_premium_seats',
            'business_price',
            'total_business_seats',
            'available_business_seats',
            'flight_type',
            'active_status',
        ]
        widgets = {
            'flight_number': forms.TextInput(attrs={'class': 'form-control'}),
            'flight_name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. Emirates Express'}),
            'origin': forms.Select(attrs={'class': 'form-select'}),
            'destination': forms.Select(attrs={'class': 'form-select'}),
            'base_price': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01'}),
            'total_seats': forms.NumberInput(attrs={'class': 'form-control'}),
            'available_seats': forms.NumberInput(attrs={'class': 'form-control'}),
            'premium_price': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01'}),
            'total_premium_seats': forms.NumberInput(attrs={'class': 'form-control'}),
            'available_premium_seats': forms.NumberInput(attrs={'class': 'form-control'}),
            'business_price': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01'}),
            'total_business_seats': forms.NumberInput(attrs={'class': 'form-control'}),
            'available_business_seats': forms.NumberInput(attrs={'class': 'form-control'}),
            'flight_type': forms.Select(attrs={'class': 'form-select'}),
            'active_status': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }

    def clean(self):
        cleaned_data = super().clean()
        origin = cleaned_data.get('origin')
        destination = cleaned_data.get('destination')
        total_seats = cleaned_data.get('total_seats')
        available_seats = cleaned_data.get('available_seats')
        total_premium_seats = cleaned_data.get('total_premium_seats')
        available_premium_seats = cleaned_data.get('available_premium_seats')
        total_business_seats = cleaned_data.get('total_business_seats')
        available_business_seats = cleaned_data.get('available_business_seats')

        if origin and destination and origin == destination:
            raise ValidationError("Origin and destination cannot be the same.")

        if total_seats is not None and available_seats is not None:
            if available_seats > total_seats:
                raise ValidationError("Available economy seats cannot be greater than total economy seats.")
                
        if total_premium_seats is not None and available_premium_seats is not None:
            if available_premium_seats > total_premium_seats:
                raise ValidationError("Available premium seats cannot be greater than total premium seats.")
                
        if total_business_seats is not None and available_business_seats is not None:
            if available_business_seats > total_business_seats:
                raise ValidationError("Available business seats cannot be greater than total business seats.")

        return cleaned_data


class FlightScheduleForm(forms.ModelForm):
    class Meta:
        model = FlightSchedule
        fields = [
            'flight',
            'departure_datetime',
            'arrival_datetime',
            'status',
            'remarks',
        ]
        widgets = {
            'flight': forms.Select(attrs={'class': 'form-select'}),
            'departure_datetime': forms.DateTimeInput(attrs={'class': 'form-control', 'type': 'datetime-local'}),
            'arrival_datetime': forms.DateTimeInput(attrs={'class': 'form-control', 'type': 'datetime-local'}),
            'status': forms.Select(attrs={'class': 'form-select'}),
            'remarks': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
        }

    def clean(self):
        cleaned_data = super().clean()
        departure = cleaned_data.get('departure_datetime')
        arrival = cleaned_data.get('arrival_datetime')

        if departure and arrival and arrival <= departure:
            raise ValidationError("Arrival datetime must be after departure datetime.")

        return cleaned_data


class PassengerForm(forms.ModelForm):
    class Meta:
        model = Passenger
        fields = [
            'first_name',
            'last_name',
            'email',
            'phone',
            'passport_or_id_no',
            'nationality',
        ]
        widgets = {
            'first_name': forms.TextInput(attrs={'class': 'form-control'}),
            'last_name': forms.TextInput(attrs={'class': 'form-control'}),
            'email': forms.EmailInput(attrs={'class': 'form-control'}),
            'phone': forms.TextInput(attrs={'class': 'form-control'}),
            'passport_or_id_no': forms.TextInput(attrs={'class': 'form-control'}),
            'nationality': forms.TextInput(attrs={'class': 'form-control'}),
        }


class BookingCreateForm(forms.Form):
    schedule = forms.ModelChoiceField(
        queryset=FlightSchedule.objects.filter(status='SCHEDULED').select_related(
            'flight',
            'flight__origin',
            'flight__destination'
        ),
        widget=forms.Select(attrs={'class': 'form-select'})
    )
    passenger = forms.ModelChoiceField(
        queryset=Passenger.objects.all().order_by('first_name', 'last_name'),
        widget=forms.Select(attrs={'class': 'form-select'})
    )
    seat_number = forms.CharField(
        required=False,
        max_length=20,
        widget=forms.TextInput(attrs={'class': 'form-control'})
    )
    baggage_charge = forms.DecimalField(
        required=False,
        initial=Decimal('0.00'),
        max_digits=12,
        decimal_places=2,
        min_value=Decimal('0.00'),
        widget=forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01'})
    )
    baggage_weight = forms.DecimalField(
        required=False,
        initial=Decimal('0.00'),
        max_digits=8,
        decimal_places=2,
        min_value=Decimal('0.00'),
        widget=forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01'})
    )
    payment_method = forms.ChoiceField(
        choices=Booking._meta.get_field('payment_method').choices,
        widget=forms.Select(attrs={'class': 'form-select'})
    )
    flight_class = forms.ChoiceField(
        choices=Booking._meta.get_field('flight_class').choices,
        widget=forms.Select(attrs={'class': 'form-select'})
    )
    service_charge = forms.DecimalField(
        required=False,
        initial=Decimal('0.00'),
        max_digits=12,
        decimal_places=2,
        min_value=Decimal('0.00'),
        widget=forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01'})
    )

    def clean(self):
        cleaned_data = super().clean()
        schedule = cleaned_data.get('schedule')
        flight_class = cleaned_data.get('flight_class')

        if schedule:
            if schedule.status != 'SCHEDULED':
                self.add_error('schedule', "Only scheduled flights can be booked.")
            
            flight = schedule.flight
            if flight_class == 'ECONOMY' and flight.available_seats <= 0:
                self.add_error('flight_class', "No economy seats available for this flight.")
            elif flight_class == 'PREMIUM' and flight.available_premium_seats <= 0:
                self.add_error('flight_class', "No premium economy seats available for this flight.")
            elif flight_class == 'BUSINESS' and flight.available_business_seats <= 0:
                self.add_error('flight_class', "No business seats available for this flight.")
        
        return cleaned_data