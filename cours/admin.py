from django.contrib import admin
from django.utils.html import format_html
from django.urls import reverse
from django.db.models import Count, Avg
from django.contrib import messages
from django.http import HttpResponse
import csv
from datetime import datetime

from cours.models import Course, Lesson, Category, Enrollment, LessonProgress, Certificate


class LessonInline(admin.TabularInline):
    model = Lesson
    extra = 1
    fields = ['title', 'lesson_type', 'order', 'duration_minutes', 'video_file', 'pdf_file']
    readonly_fields = ['created_at']
    ordering = ['order']


@admin.register(Course)
class CourseAdmin(admin.ModelAdmin):
    list_display = [
        'title', 'instructor_display', 'category', 'difficulty_badge',
        'price_display', 'enrollment_count', 'lesson_count', 
        'thumbnail_display', 'publication_status', 'created_at_formatted',
        'is_published'  # ← ajouté pour list_editable
    ]
    
    list_filter = [
        'is_free', 'difficulty', 'is_published', 'category',
        'created_at'
    ]
    
    search_fields = ['title', 'description', 'instructor__email', 'instructor__first_name', 'instructor__last_name']
    list_editable = ['is_published']
    list_per_page = 20
    ordering = ['-created_at']
    readonly_fields = ['created_at', 'updated_at', 'enrollment_stats', 'completion_stats']

    fieldsets = (
        ('Informations Générales', {
            'fields': ('title', 'description', 'category', 'instructor')
        }),
        ('Configuration du Cours', {
            'fields': ('difficulty', 'duration_hours', 'is_free', 'price', 'thumbnail'),
            'classes': ('collapse',)
        }),
        ('Publication', {
            'fields': ('is_published',),
        }),
        ('Statistiques', {
            'fields': ('enrollment_stats', 'completion_stats', 'created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )

    inlines = [LessonInline]
    actions = ['publish_courses', 'unpublish_courses', 'make_free', 'export_courses_csv']

    def instructor_display(self, obj):
        url = reverse('admin:users_customuser_change', args=[obj.instructor.id])
        return format_html('<a href="{}">{}</a>', url, obj.instructor.get_full_name() or obj.instructor.email)
    instructor_display.short_description = "Instructeur"
    instructor_display.admin_order_field = 'instructor__first_name'

    def difficulty_badge(self, obj):
        colors = {
            'beginner': '#28a745',
            'intermediate': '#ffc107', 
            'advanced': '#dc3545'
        }
        color = colors.get(obj.difficulty, '#6c757d')
        return format_html(
            '<span style="background: {}; color: white; padding: 4px 8px; border-radius: 12px; font-size: 11px;">{}</span>',
            color,
            obj.get_difficulty_display()
        )
    difficulty_badge.short_description = "Niveau"
    difficulty_badge.admin_order_field = 'difficulty'

    def price_display(self, obj):
        if obj.is_free:
            return format_html('<span style="color: #28a745; font-weight: bold;">GRATUIT</span>')
        return f"{obj.price} €"
    price_display.short_description = "Prix"
    price_display.admin_order_field = 'price'

    def enrollment_count(self, obj):
        count = obj.enrollment_set.count()
        if count > 0:
            url = reverse('admin:cours_enrollment_changelist') + f'?course__id__exact={obj.id}'
            return format_html('<a href="{}">{} inscription(s)</a>', url, count)
        return "0"
    enrollment_count.short_description = "Inscriptions"
    enrollment_count.admin_order_field = 'enrollment_count'

    def lesson_count(self, obj):
        return f"{obj.lessons.count()} leçon(s)"
    lesson_count.short_description = "Leçons"
    lesson_count.admin_order_field = 'lesson_count'

    def thumbnail_display(self, obj):
        if obj.thumbnail:
            return format_html(
                '<img src="{}" style="width: 50px; height: 50px; border-radius: 8px; object-fit: cover;" />',
                obj.thumbnail.url
            )
        return "Aucune image"
    thumbnail_display.short_description = "Miniature"

    def publication_status(self, obj):
        if obj.is_published:
            return format_html('<span style="color: #28a745;">✓ Publié</span>')
        return format_html('<span style="color: #dc3545;">✗ Brouillon</span>')
    publication_status.short_description = "Statut"
    publication_status.admin_order_field = 'is_published'

    def created_at_formatted(self, obj):
        return obj.created_at.strftime("%d/%m/%Y")
    created_at_formatted.short_description = "Créé le"
    created_at_formatted.admin_order_field = 'created_at'

    def enrollment_stats(self, obj):
        total = obj.enrollment_set.count()
        completed = obj.enrollment_set.filter(completed=True).count()
        if total > 0:
            completion_rate = (completed / total) * 100
            return format_html(
                '<strong>Total:</strong> {} | <strong>Terminés:</strong> {} | <strong>Taux:</strong> {:.1f}%',
                total, completed, completion_rate
            )
        return "Aucune inscription"
    enrollment_stats.short_description = "Statistiques d'inscription"

    def completion_stats(self, obj):
        enrollments = obj.enrollment_set.all()
        if enrollments:
            avg_progress = enrollments.aggregate(Avg('progress_percentage'))['progress_percentage__avg']
            return f"Progression moyenne: {avg_progress:.1f}%" if avg_progress else "0%"
        return "Aucune donnée"
    completion_stats.short_description = "Progression moyenne"

    def get_queryset(self, request):
        queryset = super().get_queryset(request)
        return queryset.select_related('instructor', 'category').annotate(
            enrollment_count=Count('enrollment'),
            lesson_count=Count('lessons')
        )

    def publish_courses(self, request, queryset):
        updated = queryset.update(is_published=True)
        self.message_user(request, f'{updated} cours publié(s).', messages.SUCCESS)
    publish_courses.short_description = "Publier les cours"

    def unpublish_courses(self, request, queryset):
        updated = queryset.update(is_published=False)
        self.message_user(request, f'{updated} cours dépublié(s).', messages.WARNING)
    unpublish_courses.short_description = "Dépublier les cours"

    def make_free(self, request, queryset):
        updated = queryset.update(is_free=True, price=0.00)
        self.message_user(request, f'{updated} cours rendu(s) gratuit(s).', messages.SUCCESS)
    make_free.short_description = "Rendre gratuit"

    def export_courses_csv(self, request, queryset):
        response = HttpResponse(content_type='text/csv')
        response['Content-Disposition'] = f'attachment; filename="courses_{datetime.now().strftime("%Y%m%d_%H%M%S")}.csv"'
        writer = csv.writer(response)
        writer.writerow(['Titre', 'Instructeur', 'Catégorie', 'Niveau', 'Prix', 'Gratuit', 'Publié', 'Inscriptions', 'Date de création'])
        for course in queryset:
            writer.writerow([
                course.title,
                course.instructor.get_full_name() or course.instructor.email,
                course.category.name,
                course.get_difficulty_display(),
                course.price,
                'Oui' if course.is_free else 'Non',
                'Oui' if course.is_published else 'Non',
                course.enrollment_set.count(),
                course.created_at.strftime('%d/%m/%Y')
            ])
        return response
    export_courses_csv.short_description = "Exporter en CSV"


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ['name', 'course_count', 'created_at']
    search_fields = ['name', 'description']
    readonly_fields = ['created_at']

    def course_count(self, obj):
        count = obj.course_set.count()
        if count > 0:
            url = reverse('admin:cours_course_changelist') + f'?category__id__exact={obj.id}'
            return format_html('<a href="{}">{} cours</a>', url, count)
        return "0"
    course_count.short_description = "Nombre de cours"


@admin.register(Lesson)
class LessonAdmin(admin.ModelAdmin):
    list_display = ['title', 'course', 'lesson_type', 'order', 'duration_minutes']
    list_filter = ['lesson_type', 'course__category']
    search_fields = ['title', 'course__title']
    list_editable = ['order']


@admin.register(Enrollment)
class EnrollmentAdmin(admin.ModelAdmin):
    list_display = ['user_display', 'course_display', 'progress_bar', 'enrolled_at', 'completed']
    list_filter = ['completed', 'enrolled_at', 'course__category']
    search_fields = ['user__email', 'course__title']
    readonly_fields = ['enrolled_at']

    def user_display(self, obj):
        return obj.user.get_full_name() or obj.user.email
    user_display.short_description = "Utilisateur"

    def course_display(self, obj):
        return obj.course.title
    course_display.short_description = "Cours"

    def progress_bar(self, obj):
        progress = obj.progress_percentage
        color = '#28a745' if progress == 100 else '#007bff' if progress > 50 else '#ffc107'
        return format_html(
            '<div style="width: 100px; background: #e9ecef; border-radius: 10px; overflow: hidden;">'
            '<div style="width: {}%; background: {}; height: 20px; border-radius: 10px;"></div>'
            '</div>'
            '<span style="margin-left: 10px;">{:.1f}%</span>',
            progress, color, progress
        )
    progress_bar.short_description = "Progression"


@admin.register(Certificate)
class CertificateAdmin(admin.ModelAdmin):
    list_display = ['user_display', 'course_display', 'certificate_id', 'issued_date', 'is_valid']
    list_filter = ['issued_date', 'is_valid']
    search_fields = ['user__email', 'course__title', 'certificate_id']
    readonly_fields = ['certificate_id', 'issued_date']

    def user_display(self, obj):
        return obj.user.get_full_name() or obj.user.email
    user_display.short_description = "Utilisateur"

    def course_display(self, obj):
        return obj.course.title
    course_display.short_description = "Cours"


admin.site.site_header = "Administration E-Learning"
admin.site.site_title = "E-Learning Admin"
admin.site.index_title = "Panneau d'administration"