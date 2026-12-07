from django.urls import path

from .views import CounterCheckView, CounterSummaryView

urlpatterns = [
    path("counter/check/", CounterCheckView.as_view(), name="counter-check"),
    path("counter/summary/", CounterSummaryView.as_view(), name="counter-summary"),
]
