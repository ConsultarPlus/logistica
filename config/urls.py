from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import include, path

from logistica_app.views import health

urlpatterns = [
    path('health/', health, name='health'),
    path('admin/', admin.site.urls),
    path('login/', auth_views.LoginView.as_view(), name='login'),
    path('logout/', auth_views.LogoutView.as_view(), name='logout'),
    path('', include('logistica_app.urls')),
]
