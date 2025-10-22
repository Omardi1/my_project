from django.shortcuts import render
from django.db.models import Count, Q
from rest_framework import generics, status
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework.permissions import AllowAny
from django.shortcuts import get_object_or_404
from django.utils import timezone
from .models import Course, Category, Enrollment, Lesson, LessonProgress, Certificate
from .serializers import (CourseSerializer, CategorySerializer, 
                         EnrollmentSerializer, LessonProgressSerializer)
from django.contrib.auth import get_user_model
from django.core.paginator import Paginator

User = get_user_model()

def index(request):
    # Récupérer les cours populaires (6 premiers)
    featured_courses = Course.objects.filter(is_published=True)[:6]
    
    # Récupérer les catégories
    categories = Category.objects.all()[:6]
    
    # Statistiques
    total_courses = Course.objects.filter(is_published=True).count()
    total_students = User.objects.count()
    total_instructors = User.objects.filter(course__isnull=False).distinct().count()
    
    context = {
        'featured_courses': featured_courses,
        'categories': categories,
        'total_courses': total_courses,
        'total_students': total_students,
        'total_instructors': total_instructors,
    }
    
    return render(request, 'home/index.html', context)


def cours_page(request):
    """
    Vue pour afficher la page des cours avec filtres
    """
    # Récupération des paramètres de filtre
    category_filter = request.GET.get('category', '')
    difficulty_filter = request.GET.get('difficulty', '')
    is_free_filter = request.GET.get('free', '')
    search_query = request.GET.get('search', '')
    
    # Requête de base : cours publiés
    courses = Course.objects.filter(is_published=True).select_related('category', 'instructor')
    
    # Application des filtres
    if category_filter:
        courses = courses.filter(category__id=category_filter)
    
    if difficulty_filter:
        courses = courses.filter(difficulty=difficulty_filter)
    
    if is_free_filter == 'true':
        courses = courses.filter(is_free=True)
    elif is_free_filter == 'false':
        courses = courses.filter(is_free=False)
    
    if search_query:
        courses = courses.filter(
            Q(title__icontains=search_query) | 
            Q(description__icontains=search_query) |
            Q(instructor__first_name__icontains=search_query) |
            Q(instructor__last_name__icontains=search_query)
        )
    
    # Tri par date de création (plus récent en premier)
    courses = courses.order_by('-created_at')
    
    # Pagination
    paginator = Paginator(courses, 9)  # 9 cours par page
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)
    
    # Récupération des catégories pour le filtre
    categories = Category.objects.all().order_by('name')
    
    # Calcul des statistiques
    total_courses = Course.objects.filter(is_published=True).count()
    total_students = User.objects.count()
    total_instructors = User.objects.filter(course__isnull=False).distinct().count()
    free_courses = Course.objects.filter(is_published=True, is_free=True).count()
    
    # Choix de difficulté pour le filtre
    difficulty_choices = Course.DIFFICULTY_CHOICES
    
    context = {
        'page_obj': page_obj,
        'courses': page_obj.object_list,
        'categories': categories,
        'difficulty_choices': difficulty_choices,
        'stats': {
            'total_courses': total_courses,
            'total_students': total_students,
            'total_instructors': total_instructors,
            'free_courses': free_courses
        },
        'filters': {
            'category': category_filter,
            'difficulty': difficulty_filter,
            'free': is_free_filter,
            'search': search_query
        },
        'page_title': 'Nos Cours'
    }
    
    return render(request, 'home/cours.html', context)





class CategoryListView(generics.ListAPIView):
    queryset = Category.objects.all()
    serializer_class = CategorySerializer
    permission_classes = [AllowAny]

class CourseListView(generics.ListAPIView):
    serializer_class = CourseSerializer
    permission_classes = [AllowAny]

    def get_queryset(self):
        queryset = Course.objects.filter(is_published=True)
        is_free = self.request.query_params.get('free', None)
        category = self.request.query_params.get('category', None)
        
        if is_free == 'true':
            queryset = queryset.filter(is_free=True)
        if category:
            queryset = queryset.filter(category__id=category)
            
        return queryset

class CourseDetailView(generics.RetrieveAPIView):
    queryset = Course.objects.filter(is_published=True)
    serializer_class = CourseSerializer
    permission_classes = [AllowAny]

@api_view(['POST'])
def enroll_course(request, course_id):
    course = get_object_or_404(Course, id=course_id, is_published=True)
    
    # Vérifier si déjà inscrit
    if Enrollment.objects.filter(user=request.user, course=course).exists():
        return Response({'error': 'Déjà inscrit à ce cours'}, status=status.HTTP_400_BAD_REQUEST)
    
    # Créer l'inscription
    enrollment = Enrollment.objects.create(user=request.user, course=course)
    
    return Response({
        'message': 'Inscription réussie',
        'enrollment': EnrollmentSerializer(enrollment).data
    }, status=status.HTTP_201_CREATED)

@api_view(['GET'])
def my_courses(request):
    enrollments = Enrollment.objects.filter(user=request.user).order_by('-enrolled_at')
    serializer = EnrollmentSerializer(enrollments, many=True)
    return Response(serializer.data)

@api_view(['POST'])
def mark_lesson_complete(request, lesson_id):
    lesson = get_object_or_404(Lesson, id=lesson_id)
    
    # Vérifier que l'utilisateur est inscrit au cours
    enrollment = get_object_or_404(Enrollment, user=request.user, course=lesson.course)
    
    # Marquer la leçon comme terminée
    progress, created = LessonProgress.objects.get_or_create(
        user=request.user,
        lesson=lesson,
        enrollment=enrollment,
        defaults={'completed': True, 'completed_at': timezone.now()}
    )
    
    if not created and not progress.completed:
        progress.completed = True
        progress.completed_at = timezone.now()
        progress.save()
    
    # Calculer le pourcentage de progression
    total_lessons = lesson.course.lessons.count()
    completed_lessons = LessonProgress.objects.filter(
        user=request.user,
        lesson__course=lesson.course,
        completed=True
    ).count()
    
    progress_percentage = (completed_lessons / total_lessons) * 100 if total_lessons > 0 else 0
    enrollment.progress_percentage = progress_percentage
    
    # Vérifier si le cours est terminé
    if progress_percentage == 100 and not enrollment.completed:
        enrollment.completed = True
        enrollment.completion_date = timezone.now()
        
        # Créer le certificat
        Certificate.objects.get_or_create(
            user=request.user,
            course=lesson.course
        )
    
    enrollment.save()
    
    return Response({
        'message': 'Leçon marquée comme terminée',
        'progress_percentage': progress_percentage,
        'course_completed': enrollment.completed
    })

@api_view(['GET'])
def course_progress(request, course_id):
    course = get_object_or_404(Course, id=course_id)
    enrollment = get_object_or_404(Enrollment, user=request.user, course=course)
    
    lessons_progress = LessonProgress.objects.filter(
        user=request.user,
        lesson__course=course
    )
    
    progress_data = {
        'course_title': course.title,
        'progress_percentage': enrollment.progress_percentage,
        'completed': enrollment.completed,
        'lessons': LessonProgressSerializer(lessons_progress, many=True).data
    }
    
    return Response(progress_data)

@api_view(['GET'])
def my_certificates(request):
    certificates = Certificate.objects.filter(user=request.user, is_valid=True)
    
    certificates_data = []
    for cert in certificates:
        certificates_data.append({
            'id': cert.id,
            'course_title': cert.course.title,
            'certificate_id': str(cert.certificate_id),
            'issued_date': cert.issued_date,
            'instructor_name': cert.course.instructor.get_full_name()
        })
    
    return Response(certificates_data)

@api_view(['GET'])
def certificate_detail(request, certificate_id):
    certificate = get_object_or_404(Certificate, certificate_id=certificate_id, is_valid=True)
    
    cert_data = {
        'course_title': certificate.course.title,
        'student_name': certificate.user.get_full_name(),
        'certificate_id': str(certificate.certificate_id),
        'issued_date': certificate.issued_date,
        'instructor_name': certificate.course.instructor.get_full_name(),
        'course_duration': certificate.course.duration_hours
    }
    
    return Response(cert_data)
