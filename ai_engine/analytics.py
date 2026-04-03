from decimal import Decimal
from django.db.models import Sum

from accounting.models import RecognizedRevenue, DeferredRevenue, AgentCommission, ExpenseEntry
from payments.models import Refund
from operations.models import Booking


def get_data_science_dashboard_data(user):
    role = user.user_profile.role

    if role == 'AGENT':
        agent = user.user_profile.agent_profile

        bookings = Booking.objects.filter(agent=agent)
        refunds = Refund.objects.filter(booking__agent=agent)
        commissions = AgentCommission.objects.filter(agent=agent)

        total_bookings = bookings.count()
        confirmed_bookings = bookings.filter(booking_status='CONFIRMED').count()
        cancelled_bookings = bookings.filter(booking_status='CANCELLED').count()
        completed_bookings = bookings.filter(booking_status='COMPLETED').count()

        total_sales = bookings.aggregate(total=Sum('total_amount'))['total'] or Decimal('0.00')
        total_refunds = refunds.aggregate(total=Sum('refund_amount'))['total'] or Decimal('0.00')
        total_commission = commissions.aggregate(total=Sum('commission_amount'))['total'] or Decimal('0.00')

        return {
            'role': role,
            'kpis': {
                'total_bookings': total_bookings,
                'total_sales': total_sales,
                'total_refunds': total_refunds,
                'total_commission': total_commission,
            },
            'booking_status_labels': ['Confirmed', 'Completed', 'Cancelled'],
            'booking_status_values': [confirmed_bookings, completed_bookings, cancelled_bookings],
        }

    total_recognized = RecognizedRevenue.objects.aggregate(total=Sum('amount'))['total'] or Decimal('0.00')
    total_deferred = DeferredRevenue.objects.aggregate(total=Sum('amount'))['total'] or Decimal('0.00')
    total_refunds = Refund.objects.aggregate(total=Sum('refund_amount'))['total'] or Decimal('0.00')
    total_expenses = ExpenseEntry.objects.aggregate(total=Sum('amount'))['total'] or Decimal('0.00')
    total_commission = AgentCommission.objects.aggregate(total=Sum('commission_amount'))['total'] or Decimal('0.00')
    total_bookings = Booking.objects.count()

    confirmed_bookings = Booking.objects.filter(booking_status='CONFIRMED').count()
    cancelled_bookings = Booking.objects.filter(booking_status='CANCELLED').count()
    completed_bookings = Booking.objects.filter(booking_status='COMPLETED').count()

    route_rows = RecognizedRevenue.objects.values('route_snapshot').annotate(
        total=Sum('amount')
    ).order_by('-total')[:10]

    top_agents = AgentCommission.objects.values('agent__agency_name').annotate(
        total=Sum('commission_amount')
    ).order_by('-total')[:10]

    return {
        'role': role,
        'kpis': {
            'total_recognized': total_recognized,
            'total_deferred': total_deferred,
            'total_refunds': total_refunds,
            'total_expenses': total_expenses,
            'total_commission': total_commission,
            'total_bookings': total_bookings,
        },
        'booking_status_labels': ['Confirmed', 'Completed', 'Cancelled'],
        'booking_status_values': [confirmed_bookings, completed_bookings, cancelled_bookings],
        'route_labels': [row['route_snapshot'] or 'Unknown' for row in route_rows],
        'route_values': [float(row['total']) for row in route_rows],
        'agent_labels': [row['agent__agency_name'] or 'Unknown' for row in top_agents],
        'agent_values': [float(row['total']) for row in top_agents],
    }