from django.urls import path
from . import views

app_name = 'operations'

urlpatterns = [
    path('airports/', views.airport_list, name='airport_list'),
    path('airports/create/', views.create_airport, name='create_airport'),

    path('flights/', views.flight_list, name='flight_list'),
    path('flights/create/', views.create_flight, name='create_flight'),

    path('schedules/', views.schedule_list, name='schedule_list'),
    path('schedules/create/', views.create_schedule, name='create_schedule'),
    path('schedules/<int:schedule_id>/complete/', views.mark_schedule_completed, name='mark_schedule_completed'),
    path('schedules/<int:schedule_id>/cancel/', views.cancel_schedule, name='cancel_schedule'),

    path('passengers/', views.passenger_list, name='passenger_list'),
    path('passengers/create/', views.create_passenger, name='create_passenger'),

    path('bookings/', views.booking_list, name='booking_list'),
    path('bookings/create/', views.create_booking, name='create_booking'),
    path('bookings/<int:booking_id>/cancel/', views.cancel_booking, name='cancel_booking'),
]