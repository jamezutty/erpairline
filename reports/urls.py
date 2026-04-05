from django.urls import path
from . import views

app_name = 'reports'

urlpatterns = [
    path('deferred-revenue/pdf/', views.deferred_revenue_pdf, name='deferred_revenue_pdf'),
    path('deferred-revenue/excel/', views.deferred_revenue_excel, name='deferred_revenue_excel'),

    path('recognized-revenue/pdf/', views.recognized_revenue_pdf, name='recognized_revenue_pdf'),
    path('recognized-revenue/excel/', views.recognized_revenue_excel, name='recognized_revenue_excel'),

    path('commission/pdf/', views.commission_report_pdf, name='commission_report_pdf'),
    path('commission/excel/', views.commission_report_excel, name='commission_report_excel'),

    path('refund/pdf/', views.refund_report_pdf, name='refund_report_pdf'),
    path('refund/excel/', views.refund_report_excel, name='refund_report_excel'),

    path('journal/excel/', views.journal_entries_excel, name='journal_entries_excel'),

    path('trial-balance/pdf/', views.trial_balance_pdf, name='trial_balance_pdf'),
    path('trial-balance/excel/', views.trial_balance_excel, name='trial_balance_excel'),

    path('profit-loss/pdf/', views.profit_and_loss_pdf, name='profit_and_loss_pdf'),
    path('profit-loss/excel/', views.profit_and_loss_excel, name='profit_and_loss_excel'),

    path('balance-sheet/pdf/', views.balance_sheet_pdf, name='balance_sheet_pdf'),
    path('balance-sheet/excel/', views.balance_sheet_excel, name='balance_sheet_excel'),

    path('route-profitability/excel/', views.route_profitability_excel, name='route_profitability_excel'),
    path('flight-profitability/excel/', views.flight_profitability_excel, name='flight_profitability_excel'),

    path('ticket/<int:booking_id>/pdf/', views.ticket_pdf, name='ticket_pdf'),
    path('challan/<int:booking_id>/pdf/', views.challan_pdf, name='challan_pdf'),
    path('credit-challan/<int:payment_id>/pdf/', views.credit_challan_pdf, name='credit_challan_pdf'),
]