from django.urls import path
from . import views

app_name = 'ai_engine'

urlpatterns = [
    path('dashboard/', views.ai_dashboard, name='ai_dashboard'),
    path('chatbot/', views.chatbot_view, name='chatbot'),
    path('report-summary/', views.report_summary_view, name='report_summary'),
    path('data-science-dashboard/', views.data_science_dashboard_view, name='data_science_dashboard'),
]