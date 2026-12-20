from django.urls import path

from .views import CounterCheckView, CounterMySummaryView, CounterSummaryView

urlpatterns = [
    path("counter/check/", CounterCheckView.as_view(), name="counter-check"),
    path("counter/summary/", CounterSummaryView.as_view(), name="counter-summary"),
    path("counter/my-summary/", CounterMySummaryView.as_view(), name="counter-my-summary"),
]
