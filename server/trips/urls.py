from django.urls import path

from . import views

urlpatterns = [
    path("health/", views.Health.as_view(), name="health"),
    path("places/suggest/", views.Suggest.as_view(), name="place-suggest"),
    path("places/reverse/", views.Reverse.as_view(), name="place-reverse"),
    path("trips/preview/", views.Preview.as_view(), name="trip-preview"),
    path("trips/plan/", views.Plan.as_view(), name="trip-plan"),
    path("trips/heatmap/", views.Heatmap.as_view(), name="trip-heatmap"),
]
