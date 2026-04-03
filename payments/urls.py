from django.urls import path
from . import views

app_name = 'payments'

urlpatterns = [
    path('invoices/', views.invoice_list, name='invoice_list'),
    path('payments/', views.payment_list, name='payment_list'),
    path('refunds/', views.refund_list, name='refund_list'),
    path('refunds/process/<int:booking_id>/', views.process_refund, name='process_refund'),

    path('booking/<int:booking_id>/stripe/', views.create_booking_stripe_session, name='create_booking_stripe_session'),
    path('booking/<int:booking_id>/stripe/success/', views.booking_payment_success, name='booking_payment_success'),
    path('booking/<int:booking_id>/stripe/cancel/', views.booking_payment_cancel, name='booking_payment_cancel'),

    path('agent/credit-payment/', views.agent_credit_payment_view, name='agent_credit_payment'),
    path('agent/credit-payment/create-session/', views.create_credit_stripe_session, name='create_credit_stripe_session'),
    path('agent/credit-payment/success/<int:credit_payment_id>/', views.credit_payment_success, name='credit_payment_success'),
    path('agent/credit-payment/cancel/<int:credit_payment_id>/', views.credit_payment_cancel, name='credit_payment_cancel'),
    path('agent/credit-payment/list/', views.agent_credit_payment_list, name='agent_credit_payment_list'),
]