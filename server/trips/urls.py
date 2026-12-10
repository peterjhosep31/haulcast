from django.urls import path

from . import views

urlpatterns = [
    path("health/", views.health, name="health"),
    path("places/suggest/", views.suggest, name="place-suggest"),
    path("trips/preview/", views.preview, name="trip-preview"),
    path("trips/plan/", views.plan, name="trip-plan"),
    path("trips/heatmap/", views.heatmap, name="trip-heatmap"),
]
