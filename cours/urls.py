from django.urls import path
from django.conf import settings
from django.conf.urls.static import static
from . import views

from django.urls import path
from . import views


urlpatterns = [
    path('', views.index, name='home'),  # Accueil
    path('cours/', views.cours_page, name='cours'),  # Page des cours
    path('categories/', views.CategoryListView.as_view(), name='categories'),
    path('courses/', views.CourseListView.as_view(), name='courses'),  # <--- corrigé ici
    path('courses/<int:pk>/', views.CourseDetailView.as_view(), name='course-detail'),
    path('courses/<int:course_id>/enroll/', views.enroll_course, name='enroll-course'),
    path('my-cours/', views.my_courses, name='my-cours'),
    path('lessons/<int:lesson_id>/complete/', views.mark_lesson_complete, name='mark-lesson-complete'),
    path('courses/<int:course_id>/progress/', views.course_progress, name='course-progress'),
    path('my-certificates/', views.my_certificates, name='my-certificates'),
    path('certificates/<uuid:certificate_id>/', views.certificate_detail, name='certificate-detail'),
]


if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)