from django.urls import path

from . import views

urlpatterns = [
    path("options/", views.OptionsView.as_view()),
    path("people/<str:lms_id>/", views.PersonView.as_view()),
    path("people/<str:lms_id>/sign-in-details/", views.SignInDetailsView.as_view()),
    path("buddies/", views.BuddiesView.as_view()),
    path("buddies/<str:lms_id>/", views.BuddyView.as_view()),
    path("joiners/", views.JoinersView.as_view()),
    path("joiners/<str:lms_id>/", views.JoinerView.as_view()),
    path("sso/", views.SsoView.as_view()),  # opened in the LMS's page, not called by its server
]
