from django.urls import path
from django.contrib.auth import views as auth_views
from . import views

app_name = 'repository'

urlpatterns = [
    path('', views.repository_dashboard, name='dashboard'),
    path('explore/', views.global_repository, name='global_repository'),
    path('papers/add/', views.add_paper, name='add_paper'),
    path('papers/add-coauthor-row/', views.add_coauthor_row, name='add_coauthor_row'),
    path('papers/<int:pk>/download/', views.download_paper, name='download_paper'),

    path('datasets/add/', views.add_dataset, name='add_dataset'),
    path('datasets/<int:pk>/edit/', views.edit_dataset, name='edit_dataset'),
    path('datasets/<int:pk>/delete/', views.delete_dataset, name='delete_dataset'),
    path('datasets/<int:pk>/download/', views.download_dataset, name='download_dataset'),

    path('credentials/add/', views.add_credential, name='add_credential'),
    path('credentials/<int:pk>/edit/', views.edit_credential, name='edit_credential'),
    path('credentials/<int:pk>/delete/', views.delete_credential, name='delete_credential'),
    path('credentials/<int:pk>/download/', views.download_credential, name='download_credential'),

    path('profile/', views.profile_settings, name='profile_settings'),
    path('audit-trail/', views.audit_trail, name='audit_trail'),
    path('api/docs/', views.api_docs, name='api_docs'),

    path('login/', auth_views.LoginView.as_view(template_name='repository/login.html'), name='login'),
    path('logout/', auth_views.LogoutView.as_view(next_page='/'), name='logout'),

    path('paper/<int:pk>/edit/', views.edit_paper, name='edit_paper'),
    path('paper/<int:pk>/delete/', views.delete_paper, name='delete_paper'),
]