from django.urls import path
from . import views

app_name = 'accounts'

urlpatterns = [
    path('', views.landing_page, name='landing'),
    path('portals/', views.portal_select_view, name='portal_select'),

    path('admin-login/', views.admin_login_view, name='admin_login'),
    path('staff-login/', views.staff_login_view, name='staff_login'),
    path('agent-login/', views.agent_login_view, name='agent_login'),
    path('logout/', views.logout_view, name='logout'),
    path('dashboard-router/', views.dashboard_router, name='dashboard_router'),

    path('admin-dashboard/', views.admin_dashboard, name='admin_dashboard'),
    path('staff-dashboard/', views.staff_dashboard, name='staff_dashboard'),
    path('agent-dashboard/', views.agent_dashboard, name='agent_dashboard'),


    

path('management/staff/create/', views.create_staff, name='create_staff'),
path('management/staff/list/', views.staff_list, name='staff_list'),

path('management/agents/create/', views.create_agent, name='create_agent'),
path('management/agents/list/', views.agent_list, name='agent_list'),
path('management/agents/<int:agent_id>/approve/', views.approve_agent, name='approve_agent'),
path('management/agents/<int:agent_id>/block/', views.block_agent, name='block_agent'),
path('management/agents/<int:agent_id>/unblock/', views.unblock_agent, name='unblock_agent'),
path('management/agents/<int:agent_id>/allocate-credit/', views.allocate_credit, name='allocate_credit'),
path('management/agents/<int:agent_id>/credit-history/', views.agent_credit_history, name='agent_credit_history'),
]