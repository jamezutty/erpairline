from django.urls import path
from . import views

app_name = 'accounting'

urlpatterns = [
    path('gl-accounts/', views.gl_account_list, name='gl_account_list'),
    path('seed-gl-accounts/', views.seed_gl_accounts_view, name='seed_gl_accounts'),

    path('journal-entries/', views.journal_entry_list, name='journal_entry_list'),

    path('deferred-revenue/', views.deferred_revenue_report, name='deferred_revenue_report'),
    path('recognized-revenue/', views.recognized_revenue_report, name='recognized_revenue_report'),
    path('commissions/', views.commission_report, name='commission_report'),
    path('commissions/<int:commission_id>/mark-paid/', views.mark_commission_paid, name='mark_commission_paid'),

    path('expenses/', views.expense_list, name='expense_list'),
    path('expenses/create/', views.create_expense, name='create_expense'),

    path('trial-balance/', views.trial_balance_report, name='trial_balance_report'),
    path('profit-loss/', views.profit_and_loss_report, name='profit_and_loss_report'),
    path('balance-sheet/', views.balance_sheet_report, name='balance_sheet_report'),

    path('route-profitability/', views.route_profitability_report, name='route_profitability_report'),
    path('flight-profitability/', views.flight_profitability_report, name='flight_profitability_report'),

    path('analytics/admin/', views.admin_analytics_dashboard, name='admin_analytics_dashboard'),
    path('analytics/agent/', views.agent_analytics_dashboard, name='agent_analytics_dashboard'),
]