from django.contrib import admin
from .models import Airport, Flight, FlightSchedule, Passenger, Booking, BookingPassenger, BaggageCharge

@admin.register(Airport)
class AirportAdmin(admin.ModelAdmin):
    list_display = ('code', 'name', 'city', 'country')
    search_fields = ('code', 'name', 'city', 'country')

@admin.register(Flight)
class FlightAdmin(admin.ModelAdmin):
    list_display = ('flight_number', 'flight_name', 'origin', 'destination', 'base_price', 'premium_price', 'business_price', 'total_seats', 'available_seats', 'flight_type', 'active_status')
    list_editable = ('available_seats', 'active_status', 'base_price', 'premium_price', 'business_price')
    list_filter = ('flight_type', 'active_status', 'origin', 'destination')
    search_fields = ('flight_number', 'flight_name', 'origin__code', 'destination__code')

@admin.register(FlightSchedule)
class FlightScheduleAdmin(admin.ModelAdmin):
    list_display = ('get_flight_name', 'get_available_seats', 'departure_datetime', 'arrival_datetime', 'status', 'revenue_recognized')
    list_editable = ('status',)
    list_filter = ('status', 'revenue_recognized', 'flight')
    search_fields = ('flight__flight_number',)

    def get_flight_name(self, obj):
        return str(obj.flight)
    get_flight_name.short_description = 'Flight Name'

    def get_available_seats(self, obj):
        return obj.flight.available_seats
    get_available_seats.short_description = 'Available Seats'

@admin.register(Passenger)
class PassengerAdmin(admin.ModelAdmin):
    list_display = ('first_name', 'last_name', 'email', 'phone', 'passport_or_id_no')
    search_fields = ('first_name', 'last_name', 'email', 'phone')

@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    list_display = ('booking_reference', 'agent', 'schedule', 'booking_status', 'payment_status', 'total_amount', 'seats_count')
    list_filter = ('booking_status', 'payment_status', 'payment_method')
    search_fields = ('booking_reference', 'agent__agency_name', 'schedule__flight__flight_number')

admin.site.register(BookingPassenger)
admin.site.register(BaggageCharge)
