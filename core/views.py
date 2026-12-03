import json
import os
from datetime import timedelta, date

import g4f
import stripe
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.core.mail import send_mail
from django.db.models import Count, Q, Sum
from django.http import JsonResponse, HttpResponse
from django.shortcuts import render, redirect, get_object_or_404
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import viewsets, filters
from rest_framework.permissions import IsAuthenticated

from .decorators import (
    admin_required, cto_required, manager_required,
    project_manager_required, team_lead_required,
)
from .models import (
    AuditLog, Department, Document, Employee, Invite, Meeting,
    Notification, NotificationPreference, PaymentHistory, Project,
    SlackSettings, Subscription, Task, TimeEntry, User,
)
from .serializers import (
    DepartmentSerializer, DocumentSerializer, EmployeeSerializer,
    MeetingSerializer, ProjectSerializer, TaskSerializer,
)
from .utils import (
    get_or_create_preferences, log_action, notify_document_upload,
    notify_task_assigned, notify_task_completed
)
# Imported from core.utils
from core.utils import (
    notify_meeting_created
)


@login_required
def profile(request):
    return render(request, 'core/account/profile.html')


@login_required
def profile_edit(request):
    if request.method == 'POST':
        user = request.user
        user.first_name = request.POST.get('first_name', '')
        user.last_name  = request.POST.get('last_name', '')
        user.job_title  = request.POST.get('job_title', '')
        user.phone      = request.POST.get('phone', '')
        user.bio        = request.POST.get('bio', '')

        # Handle avatar upload
        if request.FILES.get('avatar'):
            user.avatar = request.FILES['avatar']

        user.save()
        messages.success(request, 'Profile updated successfully!')
        return redirect('profile')

    return render(request, 'core/account/profile_edit.html')


@login_required
def change_password(request):
    if request.method == 'POST':
        current  = request.POST.get('current_password')
        new_pass = request.POST.get('new_password')
        confirm  = request.POST.get('confirm_password')

        if not request.user.check_password(current):
            messages.error(request, 'Current password is incorrect.')
            return redirect('change_password')

        if new_pass != confirm:
            messages.error(request, 'New passwords do not match.')
            return redirect('change_password')

        if len(new_pass) < 8:
            messages.error(request, 'Password must be at least 8 characters.')
            return redirect('change_password')

        request.user.set_password(new_pass)
        request.user.save()
        update_session_auth_hash(request, request.user)
        messages.success(request, 'Password changed successfully!')
        return redirect('profile')

    return render(request, 'core/account/change_password.html')


@login_required
def api_settings(request):
    from rest_framework.authtoken.models import Token
    token, _ = Token.objects.get_or_create(user=request.user)
    return render(request, 'core/account/api_settings.html', {'token': token})


@login_required
def regenerate_token(request):
    from rest_framework.authtoken.models import Token
    if request.method == 'POST':
        Token.objects.filter(user=request.user).delete()
        Token.objects.create(user=request.user)
        messages.success(request, 'API token regenerated!')
    return redirect('api_settings')


# -------------------------------INVITES VIEWS ---- ---------------------->


@login_required
def invite_list(request):
    invites = Invite.objects.filter(invited_by=request.user).order_by('-created_at')
    return render(request, 'invites/invite_list.html', {'invites': invites})


@login_required
def send_invite(request):
    if request.method == 'POST':
        email = request.POST.get('email', '').strip().lower()
        role  = request.POST.get('role', 'employee')

        if not email:
            messages.error(request, 'Email is required.')
            return redirect('invite_list')

        if User.objects.filter(email=email).exists():
            messages.error(request, f'{email} already has an account.')
            return redirect('invite_list')

        if Invite.objects.filter(email=email, is_used=False).exists():
            messages.error(request, f'An invite was already sent to {email}.')
            return redirect('invite_list')

        invite = Invite.objects.create(
            email=email,
            role=role,
            invited_by=request.user,
        )

        invite_url = f"{settings.SITE_URL}/invites/accept/{invite.token}/"

        try:
            send_mail(
                subject='You are invited to NexaOps',
                message=(
                    f"Hi!\n\n"
                    f"{request.user.get_full_name() or request.user.email} invited you to join NexaOps.\n\n"
                    f"Click this link to create your account:\n{invite_url}\n\n"
                    f"This link expires in 7 days.\n\n"
                    f"NexaOps Team"
                ),
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[email],
                fail_silently=True,
            )
        except Exception:
            pass

        messages.success(request, f'Invite sent to {email}!')
        return redirect('invite_list')

    return redirect('invite_list')


def accept_invite(request, token):
    invite = get_object_or_404(Invite, token=token, is_used=False)

    if invite.is_expired():
        messages.error(request, 'This invite link has expired.')
        return redirect('account_login')

    if request.method == 'POST':
        first_name = request.POST.get('first_name', '')
        last_name  = request.POST.get('last_name', '')
        password   = request.POST.get('password', '')
        confirm    = request.POST.get('confirm_password', '')

        if password != confirm:
            messages.error(request, 'Passwords do not match.')
            return render(request, 'invites/accept.html', {'invite': invite})

        if len(password) < 8:
            messages.error(request, 'Password must be at least 8 characters.')
            return render(request, 'invites/accept.html', {'invite': invite})

        if User.objects.filter(email=invite.email).exists():
            messages.error(request, 'An account with this email already exists.')
            return redirect('account_login')

        username = invite.email.split('@')[0]
        base = username
        counter = 1
        while User.objects.filter(username=username).exists():
            username = f"{base}{counter}"
            counter += 1

        user = User.objects.create_user(
            username=username,
            email=invite.email,
            first_name=first_name,
            last_name=last_name,
            password=password,
        )

        invite.is_used = True
        invite.save()

        messages.success(request, f'Welcome {first_name}! Your account has been created. Please sign in.')
        return redirect('account_login')

    return render(request, 'invites/accept.html', {'invite': invite})


@login_required
def revoke_invite(request, pk):
    invite = get_object_or_404(Invite, pk=pk, invited_by=request.user)
    if request.method == 'POST':
        invite.delete()
        messages.success(request, 'Invite revoked.')
    return redirect('invite_list')


# -------------------------------LANDING VIEWS ---- ---------------------->


def landing_home(request):
    return render(request, 'core/landing/draft3_landing_page.html')


def landing_about(request):
    return render(request, 'core/landing/about.html')


def landing_contact(request):
    from django.contrib import messages
    if request.method == 'POST':
        name    = request.POST.get('name', '')
        email   = request.POST.get('email', '')
        message = request.POST.get('message', '')
        # You can add email sending here later
        messages.success(request, f"Thanks {name}! We'll get back to you at {email} shortly.")
    return render(request, 'core/landing/contact.html')


# -------------------------------DASHBOARD VIEWS ---- ---------------------->


@login_required
def home(request):
    today = timezone.now().date()
    now = timezone.now()

    # ---------------- Top KPI cards (scoped by hierarchy) ----------------
    visible_tasks    = request.user.get_visible_tasks()
    visible_projects = request.user.get_visible_projects()
    if request.user.is_cto():
        visible_employees = Employee.objects.all()
    elif request.user.is_lead_or_above():
        visible_employees = Employee.objects.filter(user__in=request.user.get_subordinates())
    else:
        visible_employees = Employee.objects.filter(user=request.user)

    total_tasks      = visible_tasks.count()
    done_tasks       = visible_tasks.filter(status='done').count()
    total_projects   = visible_projects.count()
    total_employees  = visible_employees.count()
    meetings_today   = Meeting.objects.filter(start_time__date=today).count()

    # ---------------- Hierarchy tier counts ----------------
    cto_count = User.objects.filter(Q(role__in=['cto', 'admin']) | Q(is_superuser=True)).distinct().count()
    pm_count  = User.objects.filter(role__in=['project_manager', 'manager']).count()
    tl_count  = User.objects.filter(role='team_lead').count()
    emp_count = User.objects.filter(role='employee').count()

    company_workforce = (
        User.objects.select_related('reports_to').order_by('role', 'first_name', 'email')
        if request.user.is_cto() else User.objects.none()
    )

    # ---------------- Status breakdown (used for % / badges) ----------------
    todo_count        = visible_tasks.filter(status='todo').count()
    inprogress_count  = visible_tasks.filter(status='in_progress').count()
    review_count      = visible_tasks.filter(status='review').count()
    completion_rate   = round((done_tasks / total_tasks * 100) if total_tasks else 0)

    # ---------------- Weekly activity chart (created vs completed) ----------------
    days = get_last_7_days()
    daily_created, daily_completed, day_labels = [], [], []
    for d in days:
        daily_created.append(Task.objects.filter(created_at__date=d).count())
        daily_completed.append(Task.objects.filter(status='done', updated_at__date=d).count())
        day_labels.append(d.strftime('%a'))

    weekly_chart = {
        'labels':    day_labels,
        'created':   daily_created,
        'completed': daily_completed,
    }

    # ---------------- Billing summary ----------------
    sub    = get_or_create_subscription(request.user)
    limits = sub.get_plan_limits()

    # ---------------- NEW: Project summary (for the dashboard table) ----------------
    projects_summary = Project.objects.annotate(
        total_tasks_count=Count('tasks'),
        done_tasks_count=Count('tasks', filter=Q(tasks__status='done')),
    ).select_related('owner').order_by('-updated_at')[:6]

    # ---------------- Recent activity feed ----------------
    recent_tasks = Task.objects.select_related('assigned_to', 'project').order_by('-updated_at')[:8]

    # ---------------- Calendar: full event feed (mini calendar + modal) ----------------
    cal_tasks    = Task.objects.filter(due_date__isnull=False).select_related('project')
    cal_meetings = Meeting.objects.filter(status='scheduled').select_related('organizer')

    events = []
    for task in cal_tasks:
        events.append({
            'id':    f'task-{task.pk}',
            'title': task.title,
            'start': str(task.due_date),
            'url':   f'/tasks/{task.pk}/',
            'color': '#ef4444' if task.priority == 'critical' else
                     '#f59e0b' if task.priority == 'high' else
                     '#6366f1',
            'type':  'task',
        })
    for meeting in cal_meetings:
        events.append({
            'id':    f'meeting-{meeting.pk}',
            'title': f'📹 {meeting.title}',
            'start': meeting.start_time.isoformat(),
            'end':   meeting.end_time.isoformat(),
            'url':   f'/meetings/{meeting.pk}/',
            'color': '#10b981',
            'type':  'meeting',
        })

    # ---------------- Calendar: compact "Upcoming" preview list ----------------
    upcoming = []
    for t in Task.objects.filter(
        due_date__gte=today, status__in=['todo', 'in_progress', 'review']
    ).select_related('project').order_by('due_date')[:8]:
        upcoming.append({
            'type':     'task',
            'title':    t.title,
            'date':     t.due_date,
            'url':      f'/tasks/{t.pk}/',
            'priority': t.priority,
        })
    for m in Meeting.objects.filter(
        start_time__date__gte=today, status='scheduled'
    ).order_by('start_time')[:8]:
        upcoming.append({
            'type':     'meeting',
            'title':    m.title,
            'date':     m.start_time.date(),
            'url':      f'/meetings/{m.pk}/',
            'priority': None,
        })
    upcoming.sort(key=lambda x: x['date'])
    upcoming_events = upcoming[:6]

    context = {
        # KPI cards
        'total_tasks':     total_tasks,
        'done_tasks':      done_tasks,
        'total_projects':  total_projects,
        'total_employees': total_employees,
        'meetings_today':  meetings_today,

        # Hierarchy counts
        'cto_count': cto_count,
        'pm_count':  pm_count,
        'tl_count':  tl_count,
        'emp_count': emp_count,
        'company_workforce': company_workforce,

        # Status breakdown
        'todo_count':        todo_count,
        'inprogress_count':  inprogress_count,
        'review_count':      review_count,
        'completion_rate':   completion_rate,

        # Chart
        'weekly_chart_json': json.dumps(weekly_chart),

        # Billing
        'sub':    sub,
        'limits': limits,

        # Project summary (NEW)
        'projects_summary': projects_summary,

        # Activity
        'recent_tasks': recent_tasks,

        # Calendar
        'events':          events,           # plain list -> used via json_script in template
        'upcoming_events': upcoming_events,   # short list -> dashboard preview
    }
    return render(request, 'core/dashboard/home.html', context)

@login_required
def calendar_view(request):
    from core.models import Task
    from core.models import Meeting
    import json

    tasks    = Task.objects.filter(due_date__isnull=False).select_related('project')
    meetings = Meeting.objects.filter(status='scheduled').select_related('organizer')

    events = []

    for task in tasks:
        events.append({
            'id':    f'task-{task.pk}',
            'title': task.title,
            'start': str(task.due_date),
            'url':   f'/tasks/{task.pk}/',
            'color': '#6366f1' if task.priority == 'critical' else
                     '#f59e0b' if task.priority == 'high' else
                     '#6366f1',
            'type':  'task',
        })

    for meeting in meetings:
        events.append({
            'id':    f'meeting-{meeting.pk}',
            'title': f'📹 {meeting.title}',
            'start': meeting.start_time.isoformat(),
            'end':   meeting.end_time.isoformat(),
            'url':   f'/meetings/{meeting.pk}/',
            'color': '#059669',
            'type':  'meeting',
        })

    return render(request, 'core/dashboard/calendar.html', {
        'events': events
    })


# -------------------------------ANALYTICS VIEWS ---- ---------------------->


def get_last_7_days():
    today = date.today()
    return [(today - timedelta(days=i)) for i in range(6, -1, -1)]


def get_last_6_months():
    today = date.today()
    months = []
    for i in range(5, -1, -1):
        month = today.month - i
        year  = today.year
        while month <= 0:
            month += 12
            year  -= 1
        months.append((year, month))
    return months


@login_required
def analytics_dashboard(request):
    today     = date.today()
    this_week = today - timedelta(days=7)
    this_month_start = today.replace(day=1)

    # ---- Top KPI cards ----
    total_tasks      = Task.objects.count()
    completed_tasks  = Task.objects.filter(status='done').count()
    overdue_tasks    = Task.objects.filter(
        due_date__lt=today, status__in=['todo', 'in_progress', 'review']
    ).count()
    completion_rate  = round((completed_tasks / total_tasks * 100) if total_tasks else 0)

    active_projects    = Project.objects.filter(status='active').count()
    completed_projects = Project.objects.filter(status='completed').count()
    total_employees    = Employee.objects.count()
    active_employees   = Employee.objects.filter(status='active').count()
    meetings_this_month = Meeting.objects.filter(
        start_time__date__gte=this_month_start
    ).count()
    total_documents = Document.objects.count()

    # ---- Tasks by status (donut chart) ----
    task_status_data = {
        'labels': ['To Do', 'In Progress', 'In Review', 'Done'],
        'data': [
            Task.objects.filter(status='todo').count(),
            Task.objects.filter(status='in_progress').count(),
            Task.objects.filter(status='review').count(),
            Task.objects.filter(status='done').count(),
        ],
        'colors': ['#94a3b8', '#6366f1', '#f59e0b', '#10b981'],
    }

    # ---- Tasks by priority (bar chart) ----
    task_priority_data = {
        'labels': ['Low', 'Medium', 'High', 'Critical'],
        'data': [
            Task.objects.filter(priority='low').count(),
            Task.objects.filter(priority='medium').count(),
            Task.objects.filter(priority='high').count(),
            Task.objects.filter(priority='critical').count(),
        ],
        'colors': ['#94a3b8', '#6366f1', '#f59e0b', '#ef4444'],
    }

    # ---- Tasks completed last 7 days (line chart) ----
    days      = get_last_7_days()
    daily_completed = []
    daily_created   = []
    day_labels      = []
    for d in days:
        daily_completed.append(
            Task.objects.filter(status='done', updated_at__date=d).count()
        )
        daily_created.append(
            Task.objects.filter(created_at__date=d).count()
        )
        day_labels.append(d.strftime('%b %d'))

    weekly_chart = {
        'labels':    day_labels,
        'completed': daily_completed,
        'created':   daily_created,
    }

    # ---- Monthly task completion (last 6 months) ----
    months      = get_last_6_months()
    month_data  = []
    month_labels = []
    for year, month in months:
        count = Task.objects.filter(
            status='done',
            updated_at__year=year,
            updated_at__month=month,
        ).count()
        month_data.append(count)
        month_labels.append(date(year, month, 1).strftime('%b %Y'))

    monthly_chart = {
        'labels': month_labels,
        'data':   month_data,
    }

    # ---- Top performers (employees with most completed tasks) ----
    top_performers = User.objects.annotate(
        completed=Count('assigned_tasks', filter=Q(assigned_tasks__status='done')),
        total=Count('assigned_tasks'),
    ).filter(total__gt=0).order_by('-completed')[:5]

    # ---- Project health ----
    projects = Project.objects.annotate(
        total_tasks=Count('tasks'),
        done_tasks=Count('tasks', filter=Q(tasks__status='done')),
    ).order_by('-created_at')[:6]

    # ---- Recent activity ----
    recent_tasks = Task.objects.select_related(
        'assigned_to', 'created_by'
    ).order_by('-updated_at')[:8]

    context = {
        # KPIs
        'total_tasks':      total_tasks,
        'completed_tasks':  completed_tasks,
        'overdue_tasks':    overdue_tasks,
        'completion_rate':  completion_rate,
        'active_projects':  active_projects,
        'completed_projects': completed_projects,
        'total_employees':  total_employees,
        'active_employees': active_employees,
        'meetings_this_month': meetings_this_month,
        'total_documents':  total_documents,

        # Charts (as JSON)
        'task_status_json':   json.dumps(task_status_data),
        'task_priority_json': json.dumps(task_priority_data),
        'weekly_chart_json':  json.dumps(weekly_chart),
        'monthly_chart_json': json.dumps(monthly_chart),

        # Tables
        'top_performers': top_performers,
        'projects':       projects,
        'recent_tasks':   recent_tasks,
    }
    return render(request, 'core/analytics/dashboard.html', context)


@login_required
def ai_monthly_report(request):
    """AI generates a monthly performance report"""
    if request.method != 'POST':
        return JsonResponse({'error': 'POST required'}, status=405)

    try:
        import anthropic
        from django.conf import settings

        today = date.today()
        month_start = today.replace(day=1)

        # Gather real data
        total_tasks     = Task.objects.count()
        done_tasks      = Task.objects.filter(status='done').count()
        overdue_tasks   = Task.objects.filter(
            due_date__lt=today, status__in=['todo','in_progress','review']
        ).count()
        new_projects    = Project.objects.filter(
            created_at__date__gte=month_start
        ).count()
        meetings_held   = Meeting.objects.filter(
            start_time__date__gte=month_start,
            status='completed'
        ).count()
        active_emps     = Employee.objects.filter(status='active').count()
        docs_uploaded   = Document.objects.filter(
            created_at__date__gte=month_start
        ).count()
        completion_rate = round((done_tasks / total_tasks * 100) if total_tasks else 0)

        top_user = User.objects.annotate(
            completed=Count('assigned_tasks', filter=Q(assigned_tasks__status='done'))
        ).order_by('-completed').first()

        prompt = f"""
You are a professional business analyst. Write a concise monthly performance report for a company using NexaOps platform.

Data for {today.strftime('%B %Y')}:
- Total tasks: {total_tasks} | Completed: {done_tasks} | Overdue: {overdue_tasks}
- Completion rate: {completion_rate}%
- New projects started this month: {new_projects}
- Meetings completed: {meetings_held}
- Active employees: {active_emps}
- Documents uploaded: {docs_uploaded}
- Top performer: {top_user.get_full_name() or top_user.email if top_user else 'N/A'} ({top_user.assigned_tasks.filter(status='done').count() if top_user else 0} tasks completed)

Write a professional monthly report with:
1. Executive Summary (2-3 sentences)
2. Key Achievements
3. Areas of Concern
4. Recommendations for next month

Keep it concise, professional, and actionable. Use bullet points.
"""
        client = anthropic.Anthropic(api_key=settings.ANTHROPIC_API_KEY)
        response = client.messages.create(
            model='claude-haiku-4-5-20251001',
            max_tokens=800,
            system="You are a professional business analyst writing monthly performance reports.",
            messages=[{'role': 'user', 'content': prompt}],
        )
        report = response.content[0].text
        return JsonResponse({'report': report, 'month': today.strftime('%B %Y')})

    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)




# ==================================================
# PROJECT
# ==================================================



@login_required
def project_list(request):
    projects = Project.objects.prefetch_related('members', 'tasks').annotate(
        tasks_done_count=Count('tasks', filter=Q(tasks__status='done'))
    ).order_by('-created_at')

    status = request.GET.get('status')
    if status:
        projects = projects.filter(status=status)

    context = {
        'projects':    projects,
        'total':       Project.objects.count(),
        'active':      Project.objects.filter(status='active').count(),
        'completed':   Project.objects.filter(status='completed').count(),
        'planning':    Project.objects.filter(status='planning').count(),
        'selected_status': status or '',
    }
    return render(request, 'core/projects/project_list.html', context)


@login_required
def project_create(request):
    if request.method == 'POST':
        name        = request.POST.get('name')
        description = request.POST.get('description', '')
        status      = request.POST.get('status', 'planning')
        priority    = request.POST.get('priority', 'medium')
        start_date  = request.POST.get('start_date') or None
        end_date    = request.POST.get('end_date') or None
        member_ids  = request.POST.getlist('members')

        if not name:
            messages.error(request, 'Project name is required.')
            return redirect('project_create')

        project = Project.objects.create(
            name=name,
            description=description,
            status=status,
            priority=priority,
            start_date=start_date,
            end_date=end_date,
            owner=request.user,
        )
        log_action(request, 'create', 'Project', project.name, project.pk)
        if member_ids:
            project.members.set(member_ids)

        messages.success(request, f'Project "{project.name}" created!')
        return redirect('project_list')

    context = {'users': User.objects.all()}
    return render(request, 'core/projects/project_form.html', context)


@login_required
def project_edit(request, pk):
    project = get_object_or_404(Project, pk=pk)

    if request.method == 'POST':
        project.name        = request.POST.get('name')
        project.description = request.POST.get('description', '')
        project.status      = request.POST.get('status', 'planning')
        project.priority    = request.POST.get('priority', 'medium')
        project.start_date  = request.POST.get('start_date') or None
        project.end_date    = request.POST.get('end_date') or None
        member_ids          = request.POST.getlist('members')
        project.save()
        log_action(request, 'update', 'Project', project.name, project.pk)
        project.members.set(member_ids)
        messages.success(request, f'Project "{project.name}" updated!')
        return redirect('project_list')

    context = {
        'project': project,
        'users':   User.objects.all(),
    }
    return render(request, 'core/projects/project_form.html', context)


@login_required
def project_detail(request, pk):
    project = get_object_or_404(Project, pk=pk)
    tasks   = Task.objects.filter(project=project).select_related('assigned_to')
    context = {
        'project':      project,
        'tasks':        tasks,
        'total_tasks':  tasks.count(),
        'done_tasks':   tasks.filter(status='done').count(),
        'active_tasks': tasks.filter(status='in_progress').count(),
    }
    return render(request, 'core/projects/project_detail.html', context)


@login_required
def project_delete(request, pk):
    project = get_object_or_404(Project, pk=pk)
    if request.method == 'POST':
        name = project.name
        log_action(request, 'delete', 'Project', name, pk)
        project.delete()
        messages.success(request, f'Project "{name}" deleted.')
    return redirect('project_list')

@login_required
def project_gantt(request, pk):
    project = get_object_or_404(Project, pk=pk)
    tasks   = project.tasks.exclude(due_date__isnull=True).order_by('due_date')

    import json
    gantt_data = []
    for task in tasks:
        start = task.created_at.date()
        end   = task.due_date

        if end < start:
            end = start

        gantt_data.append({
            'id':       task.pk,
            'name':     task.title,
            'start':    start.isoformat(),
            'end':      end.isoformat(),
            'progress': 100 if task.status == 'done' else (60 if task.status == 'in_progress' else (30 if task.status == 'review' else 0)),
            'status':   task.get_status_display(),
        })

    return render(request, 'core/projects/gantt.html', {
        'project': project,
        'gantt_json': json.dumps(gantt_data),
        'has_tasks': len(gantt_data) > 0,
    })




# ==================================================
# TASKS
# ==================================================



@login_required
def task_list(request):
    tasks = Task.objects.select_related('assigned_to', 'project').order_by('-created_at')

    # Filter by status
    status = request.GET.get('status')
    if status:
        tasks = tasks.filter(status=status)

    # Filter by priority
    priority = request.GET.get('priority')
    if priority:
        tasks = tasks.filter(priority=priority)

    context = {
        'tasks':        tasks,
        'total':        Task.objects.count(),
        'todo':         Task.objects.filter(status='todo').count(),
        'in_progress':  Task.objects.filter(status='in_progress').count(),
        'done':         Task.objects.filter(status='done').count(),
        'selected_status':   status or '',
        'selected_priority': priority or '',
    }
    return render(request, 'core/tasks/task_list.html', context)


@login_required
def task_create(request):
    if request.method == 'POST':
        title       = request.POST.get('title')
        description = request.POST.get('description', '')
        priority    = request.POST.get('priority', 'medium')
        status      = request.POST.get('status', 'todo')
        due_date    = request.POST.get('due_date') or None
        assigned_id = request.POST.get('assigned_to') or None
        project_id  = request.POST.get('project') or None

        if not title:
            messages.error(request, 'Task title is required.')
            return redirect('task_create')

        task = Task.objects.create(
            title=title,
            description=description,
            priority=priority,
            status=status,
            due_date=due_date,
            assigned_to_id=assigned_id,
            project_id=project_id,
            created_by=request.user,
        )
        if task.assigned_to_id:
            notify_task_assigned(task, request.user)

        log_action(request, 'create', 'Task', task.title, task.pk)
        messages.success(request, f'Task "{task.title}" created successfully!')
        return redirect('task_list')

    context = {
        'users':    User.objects.all(),
        'projects': Project.objects.all(),
    }
    return render(request, 'core/tasks/task_form.html', context)


@login_required
def task_edit(request, pk):
    task = get_object_or_404(Task, pk=pk)

    if request.method == 'POST':
        task.title       = request.POST.get('title')
        task.description = request.POST.get('description', '')
        task.priority    = request.POST.get('priority', 'medium')
        task.status      = request.POST.get('status', 'todo')
        task.due_date    = request.POST.get('due_date') or None
        assigned_id      = request.POST.get('assigned_to') or None
        project_id       = request.POST.get('project') or None
        task.assigned_to_id = assigned_id
        task.project_id     = project_id
        task.save()
        log_action(request, 'update', 'Task', task.title, task.pk)
        if task.status == 'done':
            notify_task_completed(task)
        notify_task_assigned(task, request.user)
        notify_slack_task_assigned(task)
        messages.success(request, f'Task "{task.title}" updated!')
        return redirect('task_list')

    context = {
        'task':     task,
        'users':    User.objects.all(),
        'projects': Project.objects.all(),
    }
    return render(request, 'core/tasks/task_form.html', context)


@login_required
def task_delete(request, pk):
    task = get_object_or_404(Task, pk=pk)
    if request.method == 'POST':
        name = task.title
        log_action(request, 'delete', 'Task', task.title, task.pk)
        task.delete()
        messages.success(request, f'Task "{name}" deleted.')
    return redirect('task_list')


@login_required
def task_detail(request, pk):
    task = get_object_or_404(Task, pk=pk)
    return render(request, 'core/tasks/task_detail.html', {'task': task})


@login_required
def kanban_board(request):
    projects = Project.objects.all()
    selected_project = request.GET.get('project')
    
    tasks_qs = Task.objects.select_related('assigned_to', 'project', 'created_by')
    if selected_project:
        tasks_qs = tasks_qs.filter(project_id=selected_project)
    
    context = {
        'todo':        tasks_qs.filter(status='todo').order_by('-created_at'),
        'in_progress': tasks_qs.filter(status='in_progress').order_by('-created_at'),
        'review':      tasks_qs.filter(status='review').order_by('-created_at'),
        'done':        tasks_qs.filter(status='done').order_by('-created_at'),
        'projects':    projects,
        'selected_project': selected_project or '',
    }
    return render(request, 'core/tasks/kanban.html', context)


@login_required
def task_update_status(request, pk):
    """AJAX endpoint — update task status from kanban drag"""
    if request.method == 'POST':
        import json
        data   = json.loads(request.body)
        status = data.get('status')
        task   = get_object_or_404(Task, pk=pk)
        valid  = ['todo', 'in_progress', 'review', 'done']
        if status in valid:
            task.status = status
            task.save()
            return JsonResponse({'ok': True, 'status': task.get_status_display()})
    return JsonResponse({'ok': False}, status=400)


@login_required
def add_comment(request, task_pk):
    task = get_object_or_404(Task, pk=task_pk)
    if request.method == 'POST':
        content = request.POST.get('content', '').strip()
        if content:
            from .models import Comment
            Comment.objects.create(
                task=task,
                author=request.user,
                content=content,
            )
            # Send notification to task assignee
            if task.assigned_to and task.assigned_to != request.user:
                try:
                    from notifications.utils import send_notification
                    send_notification(
                        recipient=task.assigned_to,
                        sender=request.user,
                        notif_type='general',
                        title=f'New comment on: {task.title}',
                        message=f'{request.user.get_full_name() or request.user.email} commented: "{content[:80]}"',
                        link=f'/tasks/{task.pk}/',
                    )
                except Exception:
                    pass
            messages.success(request, 'Comment added.')
    return redirect('task_detail', pk=task_pk)


@login_required
def delete_comment(request, pk):
    from .models import Comment
    comment = get_object_or_404(Comment, pk=pk, author=request.user)
    task_pk = comment.task.pk
    if request.method == 'POST':
        comment.delete()
        messages.success(request, 'Comment deleted.')
    return redirect('task_detail', pk=task_pk)

@login_required
def export_tasks_excel(request):
    import openpyxl
    from django.http import HttpResponse

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Tasks"

    # Header row
    headers = ['ID', 'Title', 'Status', 'Priority', 'Project', 'Assigned To', 'Due Date', 'Created']
    for col, header in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col, value=header)
        cell.font = openpyxl.styles.Font(bold=True)
        cell.fill = openpyxl.styles.PatternFill(fill_type='solid', fgColor='4F46E5')
        cell.font = openpyxl.styles.Font(bold=True, color='FFFFFF')

    # Data rows
    tasks = Task.objects.select_related('project', 'assigned_to').order_by('-created_at')
    for row, task in enumerate(tasks, 2):
        ws.cell(row=row, column=1, value=task.pk)
        ws.cell(row=row, column=2, value=task.title)
        ws.cell(row=row, column=3, value=task.get_status_display())
        ws.cell(row=row, column=4, value=task.get_priority_display())
        ws.cell(row=row, column=5, value=task.project.name if task.project else '')
        ws.cell(row=row, column=6, value=task.assigned_to.get_full_name() if task.assigned_to else 'Unassigned')
        ws.cell(row=row, column=7, value=str(task.due_date) if task.due_date else '')
        ws.cell(row=row, column=8, value=str(task.created_at.date()))

    # Auto-fit columns
    for col in ws.columns:
        max_len = max(len(str(cell.value or '')) for cell in col)
        ws.column_dimensions[col[0].column_letter].width = min(max_len + 4, 40)

    response = HttpResponse(
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )
    response['Content-Disposition'] = 'attachment; filename="nexaops_tasks.xlsx"'
    wb.save(response)
    return response


@login_required
def export_tasks_pdf(request):
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib import colors
    from reportlab.lib.units import cm
    from django.http import HttpResponse
    import io

    buffer = io.BytesIO()
    doc    = SimpleDocTemplate(buffer, pagesize=landscape(A4), leftMargin=1*cm, rightMargin=1*cm, topMargin=1.5*cm, bottomMargin=1*cm)
    styles = getSampleStyleSheet()
    elements = []

    # Title
    title_style = ParagraphStyle('title', parent=styles['Heading1'], fontSize=18, textColor=colors.HexColor('#4F46E5'), spaceAfter=6)
    elements.append(Paragraph('NexaOps — Task Report', title_style))
    elements.append(Paragraph(f'Generated on {__import__("datetime").date.today().strftime("%B %d, %Y")}', styles['Normal']))
    elements.append(Spacer(1, 0.5*cm))

    # Table data
    data = [['#', 'Task Title', 'Status', 'Priority', 'Project', 'Assigned To', 'Due Date']]
    tasks = Task.objects.select_related('project', 'assigned_to').order_by('-created_at')[:100]
    for task in tasks:
        data.append([
            str(task.pk),
            task.title[:50] + ('...' if len(task.title) > 50 else ''),
            task.get_status_display(),
            task.get_priority_display(),
            task.project.name[:20] if task.project else '—',
            task.assigned_to.get_full_name()[:20] if task.assigned_to else 'Unassigned',
            str(task.due_date) if task.due_date else '—',
        ])

    table = Table(data, colWidths=[1.2*cm, 7*cm, 3*cm, 3*cm, 4*cm, 4*cm, 3*cm])
    table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#4F46E5')),
        ('TEXTCOLOR',  (0, 0), (-1, 0), colors.white),
        ('FONTNAME',   (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE',   (0, 0), (-1, 0), 9),
        ('FONTSIZE',   (0, 1), (-1, -1), 8),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#F8F9FF')]),
        ('GRID',       (0, 0), (-1, -1), 0.3, colors.HexColor('#E2E8F0')),
        ('VALIGN',     (0, 0), (-1, -1), 'MIDDLE'),
        ('TOPPADDING', (0, 0), (-1, -1), 5),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
        ('LEFTPADDING', (0, 0), (-1, -1), 6),
    ]))
    elements.append(table)

    doc.build(elements)
    buffer.seek(0)
    response = HttpResponse(buffer, content_type='application/pdf')
    response['Content-Disposition'] = 'attachment; filename="nexaops_tasks.pdf"'
    return response




# ==================================================
# EMPLOYEES
# ==================================================



@login_required
def employee_list(request):
    employees = Employee.objects.select_related('user', 'department').order_by('-created_at')

    status = request.GET.get('status')
    if status:
        employees = employees.filter(status=status)

    search = request.GET.get('search', '')
    if search:
        employees = employees.filter(
            user__first_name__icontains=search
        ) | employees.filter(
            user__last_name__icontains=search
        ) | employees.filter(
            user__email__icontains=search
        )

    context = {
        'employees':    employees,
        'total':        Employee.objects.count(),
        'active':       Employee.objects.filter(status='active').count(),
        'on_leave':     Employee.objects.filter(status='on_leave').count(),
        'inactive':     Employee.objects.filter(status='inactive').count(),
        'departments':  Department.objects.all(),
        'selected_status': status or '',
        'search': search,
    }
    return render(request, 'core/employees/employee_list.html', context)


@manager_required
@login_required
def employee_create(request):
    if request.method == 'POST':
        # User fields
        first_name  = request.POST.get('first_name', '')
        last_name   = request.POST.get('last_name', '')
        email       = request.POST.get('email', '')
        job_title   = request.POST.get('job_title', '')
        phone       = request.POST.get('phone', '')

        # Employee fields
        employee_id     = request.POST.get('employee_id', '')
        department_id   = request.POST.get('department') or None
        status          = request.POST.get('status', 'active')
        date_of_joining = request.POST.get('date_of_joining') or None
        salary          = request.POST.get('salary') or None

        if not email:
            messages.error(request, 'Email is required.')
            return redirect('employee_create')

        if User.objects.filter(email=email).exists():
            messages.error(request, 'A user with this email already exists.')
            return redirect('employee_create')

        # Create user
        username = email.split('@')[0]
        base     = username
        counter  = 1
        while User.objects.filter(username=username).exists():
            username = f"{base}{counter}"
            counter += 1

        user = User.objects.create_user(
            username=username,
            email=email,
            first_name=first_name,
            last_name=last_name,
            job_title=job_title,
            phone=phone,
            role=request.POST.get('role', 'employee'),
            password='NexaOps@2026',
        )

        employee = Employee.objects.create(
            user=user,
            employee_id=employee_id or f'EMP{User.objects.count():04d}',
            department_id=department_id,
            status=status,
            date_of_joining=date_of_joining,
            salary=salary,
        )
        log_action(request, 'create', 'Employee', user.get_full_name(), employee.pk)

        messages.success(request, f'Employee {first_name} {last_name} added successfully! Default password: NexaOps@2026')
        return redirect('employee_list')

    context = {
        'departments': Department.objects.all(),
        'emp_count':   Employee.objects.count() + 1,
    }
    return render(request, 'core/employees/employee_form.html', context)


@manager_required
@login_required
def employee_edit(request, pk):
    employee = get_object_or_404(Employee, pk=pk)
    user     = employee.user

    if request.method == 'POST':
        user.first_name = request.POST.get('first_name', '')
        user.last_name = request.POST.get('last_name', '')
        user.job_title = request.POST.get('job_title', '')
        user.phone = request.POST.get('phone', '')
        user.role = request.POST.get('role', user.role)
        user.save()

        employee.employee_id = request.POST.get('employee_id', employee.employee_id)
        employee.department_id = request.POST.get('department') or None
        employee.status = request.POST.get('status', 'active')
        employee.date_of_joining = request.POST.get('date_of_joining') or None
        employee.salary = request.POST.get('salary') or None
        employee.save()
        log_action(request, 'update', 'Employee', user.get_full_name(), employee.pk)

        messages.success(request, f'Employee {user.get_full_name()} updated!')
        return redirect('employee_list')

    context = {
        'employee':    employee,
        'departments': Department.objects.all(),
    }
    return render(request, 'core/employees/employee_form.html', context)


@login_required
def employee_detail(request, pk):
    employee = get_object_or_404(Employee, pk=pk)
    context  = {
        'employee': employee,
        'tasks':    employee.user.assigned_tasks.order_by('-created_at')[:5],
    }
    return render(request, 'core/employees/employee_detail.html', context)


@manager_required
@login_required
def employee_delete(request, pk):
    employee = get_object_or_404(Employee, pk=pk)
    if request.method == 'POST':
        name = employee.user.get_full_name()
        log_action(request, 'delete', 'Employee', name, pk)
        employee.user.delete()
        messages.success(request, f'Employee {name} removed.')
    return redirect('employee_list')


# ---------- Departments ----------

@login_required
def department_list(request):
    departments = Department.objects.all()
    return render(request, 'core/employees/department_list.html', {'departments': departments})


@manager_required
@login_required
def department_create(request):
    if request.method == 'POST':
        name        = request.POST.get('name', '').strip()
        description = request.POST.get('description', '')
        if not name:
            messages.error(request, 'Department name is required.')
            return redirect('department_create')
        if Department.objects.filter(name=name).exists():
            messages.error(request, 'Department already exists.')
            return redirect('department_create')
        Department.objects.create(name=name, description=description)
        messages.success(request, f'Department "{name}" created!')
        return redirect('department_list')
    return render(request, 'core/employees/department_form.html')


@manager_required
@login_required
def department_delete(request, pk):
    dept = get_object_or_404(Department, pk=pk)
    if request.method == 'POST':
        dept.delete()
        messages.success(request, 'Department deleted.')
    return redirect('department_list')




# ==================================================
# MEETINGS
# ==================================================



@login_required
def meeting_list(request):
    meetings = Meeting.objects.prefetch_related('attendees').order_by('-start_time')

    status = request.GET.get('status')
    if status:
        meetings = meetings.filter(status=status)

    from .models import GoogleCalendarToken
    is_google_connected = GoogleCalendarToken.objects.filter(user=request.user).exists()

    context = {
        'meetings':   meetings,
        'total':      Meeting.objects.count(),
        'scheduled':  Meeting.objects.filter(status='scheduled').count(),
        'completed':  Meeting.objects.filter(status='completed').count(),
        'cancelled':  Meeting.objects.filter(status='cancelled').count(),
        'selected_status': status or '',
        'is_google_connected': is_google_connected,
    }
    return render(request, 'core/meetings/meeting_list.html', context)


@login_required
def meeting_create(request):
    if request.method == 'POST':
        title        = request.POST.get('title', '')
        description  = request.POST.get('description', '')
        start_time   = request.POST.get('start_time')
        end_time     = request.POST.get('end_time')
        location     = request.POST.get('location', '')
        meeting_link = request.POST.get('meeting_link', '')
        attendee_ids = request.POST.getlist('attendees')

        if not title or not start_time or not end_time:
            messages.error(request, 'Title, start time and end time are required.')
            return redirect('meeting_create')

        meeting = Meeting.objects.create(
            title=title,
            description=description,
            start_time=start_time,
            end_time=end_time,
            location=location,
            meeting_link=meeting_link,
            organizer=request.user,
            status='scheduled',
        )
        if attendee_ids:
            meeting.attendees.set(attendee_ids)
        notify_meeting_created(meeting)

        from .google_calendar import sync_meeting_to_google
        sync_meeting_to_google(meeting)

        messages.success(request, f'Meeting "{title}" scheduled!')
        return redirect('meeting_list')

    context = {'users': User.objects.all()}
    return render(request, 'core/meetings/meeting_form.html', context)


@login_required
def meeting_edit(request, pk):
    meeting = get_object_or_404(Meeting, pk=pk)

    if request.method == 'POST':
        meeting.title        = request.POST.get('title', meeting.title)
        meeting.description  = request.POST.get('description', '')
        meeting.start_time   = request.POST.get('start_time')
        meeting.end_time     = request.POST.get('end_time')
        meeting.location     = request.POST.get('location', '')
        meeting.meeting_link = request.POST.get('meeting_link', '')
        meeting.status       = request.POST.get('status', meeting.status)
        meeting.notes        = request.POST.get('notes', '')
        attendee_ids         = request.POST.getlist('attendees')
        meeting.save()
        meeting.attendees.set(attendee_ids)

        from .google_calendar import sync_meeting_to_google
        sync_meeting_to_google(meeting)

        messages.success(request, f'Meeting "{meeting.title}" updated!')
        return redirect('meeting_list')

    context = {
        'meeting': meeting,
        'users':   User.objects.all(),
        'start_fmt': meeting.start_time.strftime('%Y-%m-%dT%H:%M'),
        'end_fmt':   meeting.end_time.strftime('%Y-%m-%dT%H:%M'),
    }
    return render(request, 'core/meetings/meeting_form.html', context)


@login_required
def meeting_detail(request, pk):
    meeting = get_object_or_404(Meeting, pk=pk)
    # Check calendar connection status to show details correctly
    from .models import GoogleCalendarToken
    is_google_connected = GoogleCalendarToken.objects.filter(user=request.user).exists()
    return render(request, 'core/meetings/meeting_detail.html', {
        'meeting': meeting,
        'is_google_connected': is_google_connected
    })


@login_required
def meeting_delete(request, pk):
    meeting = get_object_or_404(Meeting, pk=pk)
    if request.method == 'POST':
        name = meeting.title
        from .google_calendar import delete_meeting_from_google
        delete_meeting_from_google(meeting)
        meeting.delete()
        messages.success(request, f'Meeting "{name}" deleted.')
    return redirect('meeting_list')


# -------------------------------GOOGLE CALENDAR OAUTH VIEWS ---------------------->
import os
from google_auth_oauthlib.flow import Flow

# Allow HTTP for local OAuth development flow
os.environ['OAUTHLIB_INSECURE_TRANSPORT'] = '1'

@login_required
def connect_google_calendar(request):
    """
    Initializes the Google OAuth flow and redirects the user to Google's consent screen.
    """
    from django.urls import reverse
    
    flow = Flow.from_client_config(
        {
            "web": {
                "client_id": settings.GOOGLE_CLIENT_ID,
                "client_secret": settings.GOOGLE_CLIENT_SECRET,
                "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                "token_uri": "https://oauth2.googleapis.com/token",
            }
        },
        scopes=['https://www.googleapis.com/auth/calendar']
    )
    flow.redirect_uri = request.build_absolute_uri(reverse('google_calendar_callback'))
    
    # We require offline access to obtain a refresh token.
    # prompt='consent' ensures Google displays the consent screen even if authorized before.
    authorization_url, state = flow.authorization_url(
        access_type='offline',
        prompt='consent',
        include_granted_scopes='true'
    )
    
    request.session['oauth_state'] = state
    return redirect(authorization_url)


@login_required
def google_calendar_callback(request):
    """
    Handles the callback from Google, exchanges authorization code for tokens,
    and stores them in GoogleCalendarToken.
    """
    from django.urls import reverse
    
    state = request.session.get('oauth_state')
    if not state:
        messages.error(request, 'Session state expired. Please try connecting again.')
        return redirect('meeting_list')

    flow = Flow.from_client_config(
        {
            "web": {
                "client_id": settings.GOOGLE_CLIENT_ID,
                "client_secret": settings.GOOGLE_CLIENT_SECRET,
                "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                "token_uri": "https://oauth2.googleapis.com/token",
            }
        },
        scopes=['https://www.googleapis.com/auth/calendar'],
        state=state
    )
    flow.redirect_uri = request.build_absolute_uri(reverse('google_calendar_callback'))

    authorization_response = request.build_absolute_uri()
    try:
        flow.fetch_token(authorization_response=authorization_response)
    except Exception as e:
        messages.error(request, f'Failed to fetch token from Google: {e}')
        return redirect('meeting_list')

    credentials = flow.credentials

    expires_at = None
    if credentials.expiry:
        expires_at = timezone.make_aware(credentials.expiry) if timezone.is_naive(credentials.expiry) else credentials.expiry

    # Store or update the token in the database
    from .models import GoogleCalendarToken
    GoogleCalendarToken.objects.update_or_create(
        user=request.user,
        defaults={
            'access_token': credentials.token,
            'refresh_token': credentials.refresh_token or GoogleCalendarToken.objects.filter(user=request.user).values_list('refresh_token', flat=True).first(),
            'token_uri': credentials.token_uri,
            'client_id': credentials.client_id,
            'client_secret': credentials.client_secret,
            'scopes': ','.join(credentials.scopes),
            'expires_at': expires_at,
        }
    )

    messages.success(request, 'Google Calendar successfully connected!')
    return redirect('meeting_list')


@login_required
def disconnect_google_calendar(request):
    """
    Disconnects the user's Google Calendar integration.
    """
    if request.method == 'POST':
        from .models import GoogleCalendarToken
        GoogleCalendarToken.objects.filter(user=request.user).delete()
        messages.success(request, 'Google Calendar disconnected.')
    return redirect('meeting_list')



@login_required
def meeting_summarize(request, pk):
    """AI summarize meeting notes"""
    import anthropic, json
    from django.conf import settings
    from django.http import JsonResponse

    meeting = get_object_or_404(Meeting, pk=pk)

    if request.method == 'POST':
        try:
            client = anthropic.Anthropic(api_key=settings.ANTHROPIC_API_KEY)
            content = meeting.notes or meeting.description or meeting.title

            response = client.messages.create(
                model='claude-haiku-4-5-20251001',
                max_tokens=400,
                system="You are a professional meeting analyst. Create clear, concise meeting summaries with key points and action items.",
                messages=[{
                    'role': 'user',
                    'content': (
                        f"Summarize this meeting:\n"
                        f"Title: {meeting.title}\n"
                        f"Date: {meeting.start_time.strftime('%B %d, %Y')}\n"
                        f"Notes: {content}\n\n"
                        f"Provide: 1) Brief summary 2) Key decisions 3) Action items"
                    )
                }],
            )
            summary = response.content[0].text
            meeting.ai_summary = summary
            meeting.save()
            return JsonResponse({'summary': summary})
        except Exception as e:
            return JsonResponse({'error': str(e)}, status=500)

    return JsonResponse({'error': 'POST required'}, status=405)




# ==================================================
# DOCUMENTS
# ==================================================
  


@login_required
def document_list(request):
    documents = Document.objects.select_related('uploaded_by').order_by('-created_at')

    category = request.GET.get('category')
    if category:
        documents = documents.filter(category=category)

    search = request.GET.get('search', '')
    if search:
        documents = documents.filter(title__icontains=search)

    context = {
        'documents':  documents,
        'total':      Document.objects.count(),
        'general':    Document.objects.filter(category='general').count(),
        'policy':     Document.objects.filter(category='policy').count(),
        'other':      Document.objects.exclude(category__in=['general', 'policy']).count(),
        'selected_category': category or '',
        'search': search,
        'categories': Document.CATEGORY_CHOICES,
    }
    return render(request, 'core/documents/document_list.html', context)


@login_required
def document_upload(request):
    if request.method == 'POST':
        title       = request.POST.get('title', '')
        description = request.POST.get('description', '')
        category    = request.POST.get('category', 'general')
        file        = request.FILES.get('file')

        if not title or not file:
            messages.error(request, 'Title and file are required.')
            return redirect('document_upload')

        doc = Document.objects.create(
            title=title,
            description=description,
            category=category,
            file=file,
            uploaded_by=request.user,
        )
        notify_document_upload(doc)
        messages.success(request, f'Document "{title}" uploaded successfully!')
        return redirect('document_list')

    return render(request, 'core/documents/document_upload.html')


@login_required
def document_delete(request, pk):
    doc = get_object_or_404(Document, pk=pk)
    if request.method == 'POST':
        # Delete the actual file
        if doc.file and os.path.exists(doc.file.path):
            os.remove(doc.file.path)
        title = doc.title
        doc.delete()
        messages.success(request, f'Document "{title}" deleted.')
    return redirect('document_list')


@login_required
def document_summarize(request, pk):
    document = get_object_or_404(Document, pk=pk)
    if request.method == 'POST':
        try:
            import anthropic
            client = anthropic.Anthropic(api_key=settings.ANTHROPIC_API_KEY)
            content = document.description or f"Document titled: {document.title}"

            response = client.messages.create(
                model='claude-haiku-4-5-20251001',
                max_tokens=400,
                system="You are a document analyst. Summarize business documents clearly and extract key points.",
                messages=[{
                    'role': 'user',
                    'content': f"Summarize this document:\nTitle: {document.title}\nCategory: {document.category}\nDescription: {content}"
                }],
            )
            summary = response.content[0].text
            document.ai_summary = summary
            document.save()
            return JsonResponse({'summary': summary})
        except Exception as e:
            return JsonResponse({'error': str(e)}, status=500)

    return JsonResponse({'error': 'POST required'}, status=405)


@login_required
def document_edit(request, pk):
    doc = get_object_or_404(Document, pk=pk)
    if request.method == 'POST':
        doc.title = request.POST.get('title', doc.title)
        doc.description = request.POST.get('description', doc.description)
        doc.category = request.POST.get('category', doc.category)
        doc.save()
        messages.success(request, f'Document "{doc.title}" updated.')
        return redirect('document_list')

    return render(request, 'core/documents/document_form.html', {'document': doc, 'categories': Document.CATEGORY_CHOICES})




# ==================================================
# BILLING
# ==================================================



def get_or_create_subscription(user):
    sub, _ = Subscription.objects.get_or_create(user=user)
    return sub


# ---- Public pricing page ----
def pricing_page(request):
    return render(request, 'core/billing/pricing.html')


# ---- Billing dashboard ----
@login_required
def billing_dashboard(request):
    sub = get_or_create_subscription(request.user)
    payments = PaymentHistory.objects.filter(user=request.user)[:10]
    context = {
        'sub':       sub,
        'payments':  payments,
        'limits':    sub.get_plan_limits(),
        'pub_key':   settings.STRIPE_PUBLISHABLE_KEY,
    }
    return render(request, 'core/billing/dashboard.html', context)


# ---- Create Stripe Checkout Session ----
@login_required
def create_checkout_session(request, plan):
    price_map = {
        'pro':        settings.STRIPE_PRO_PRICE_ID,
        'enterprise': settings.STRIPE_ENTERPRISE_PRICE_ID,
    }
    price_id = price_map.get(plan)
    if not price_id:
        messages.error(request, 'Invalid plan selected.')
        return redirect('billing_dashboard')

    price_id = price_id.strip()
    sub = get_or_create_subscription(request.user)

    try:
        # Dynamically fetch active price ID if a Product ID (prod_...) is configured
        if price_id.startswith('prod_'):
            prices = stripe.Price.list(product=price_id, active=True, limit=1)
            if prices.data:
                price_id = prices.data[0].id
            else:
                messages.error(request, f'No active price found for product {price_id}.')
                return redirect('billing_dashboard')

        # Get or create Stripe customer
        if sub.stripe_customer_id:
            customer_id = sub.stripe_customer_id
        else:
            customer = stripe.Customer.create(
                email=request.user.email,
                name=request.user.get_full_name() or request.user.email,
                metadata={'user_id': request.user.pk},
            )
            customer_id = customer.id
            sub.stripe_customer_id = customer_id
            sub.save()

        # Create checkout session
        site_url = request.build_absolute_uri('/').rstrip('/')
        session = stripe.checkout.Session.create(
            customer=customer_id,
            payment_method_types=['card'],
            line_items=[{'price': price_id, 'quantity': 1}],
            mode='subscription',
            success_url=f"{site_url}/billing/success/?session_id={{CHECKOUT_SESSION_ID}}",
            cancel_url=f"{site_url}/billing/",
            metadata={
                'user_id': request.user.pk,
                'plan':    plan,
            },
        )
        return redirect(session.url)

    except stripe.error.StripeError as e:
        messages.error(request, f'Payment error: {str(e)}')
        return redirect('core/billing_dashboard')


# ---- Success page after payment ----
@login_required
def checkout_success(request):
    session_id = request.GET.get('session_id')
    if session_id:
        try:
            session = stripe.checkout.Session.retrieve(session_id)
            plan    = session.metadata.get('plan', 'pro')
            sub     = get_or_create_subscription(request.user)
            sub.plan   = plan
            sub.status = 'active'
            sub.stripe_subscription_id = session.subscription or ''
            sub.save()
            messages.success(request, f'Welcome to NexaOps {plan.title()}! Your subscription is now active.')
        except Exception:
            pass
    return render(request, 'core/billing/success.html')


# ---- Cancel subscription ----
@admin_required
@login_required
def cancel_subscription(request):
    if request.method == 'POST':
        sub = get_or_create_subscription(request.user)
        try:
            if sub.stripe_subscription_id:
                stripe.Subscription.modify(
                    sub.stripe_subscription_id,
                    cancel_at_period_end=True,
                )
                sub.cancel_at_period_end = True
                sub.save()
                messages.success(request, 'Subscription cancelled. You can use Pro features until the end of your billing period.')
            else:
                sub.plan   = 'free'
                sub.status = 'active'
                sub.save()
                messages.success(request, 'Subscription cancelled.')
        except stripe.error.StripeError as e:
            messages.error(request, f'Error: {str(e)}')
    return redirect('billing_dashboard')


# ---- Stripe Webhook ----
@csrf_exempt
@require_POST
def stripe_webhook(request):
    payload    = request.body
    sig_header = request.META.get('HTTP_STRIPE_SIGNATURE', '')

    try:
        event = stripe.Webhook.construct_event(
            payload, sig_header, settings.STRIPE_WEBHOOK_SECRET
        )
    except (ValueError, stripe.error.SignatureVerificationError):
        return HttpResponse(status=400)

    if event['type'] == 'checkout.session.completed':
        session  = event['data']['object']
        user_id  = session['metadata'].get('user_id')
        plan     = session['metadata'].get('plan', 'pro')
        try:
            user = User.objects.get(pk=user_id)
            sub  = get_or_create_subscription(user)
            sub.plan   = plan
            sub.status = 'active'
            sub.stripe_subscription_id = session.get('subscription', '')
            sub.save()
        except User.DoesNotExist:
            pass

    elif event['type'] == 'invoice.payment_succeeded':
        invoice    = event['data']['object']
        customer_id = invoice.get('customer')
        try:
            sub = Subscription.objects.get(stripe_customer_id=customer_id)
            PaymentHistory.objects.create(
                user=sub.user,
                stripe_invoice_id=invoice.get('id', ''),
                amount=invoice.get('amount_paid', 0) / 100,
                currency=invoice.get('currency', 'usd'),
                status='paid',
                description=f"NexaOps {sub.plan.title()} Plan",
                invoice_url=invoice.get('hosted_invoice_url', ''),
            )
        except Subscription.DoesNotExist:
            pass

    elif event['type'] == 'customer.subscription.deleted':
        subscription = event['data']['object']
        try:
            sub = Subscription.objects.get(
                stripe_subscription_id=subscription['id']
            )
            sub.plan   = 'free'
            sub.status = 'active'
            sub.cancel_at_period_end = False
            sub.save()
        except Subscription.DoesNotExist:
            pass

    elif event['type'] == 'invoice.payment_failed':
        invoice     = event['data']['object']
        customer_id = invoice.get('customer')
        try:
            sub = Subscription.objects.get(stripe_customer_id=customer_id)
            sub.status = 'past_due'
            sub.save()
        except Subscription.DoesNotExist:
            pass

    return HttpResponse(status=200)


# ----------------------Timetracking------------------------->


@login_required
def timesheet(request):
    entries = TimeEntry.objects.filter(user=request.user).select_related('task', 'project')

    # Week filter
    week_start = date.today() - timedelta(days=date.today().weekday())
    week_end   = week_start + timedelta(days=6)

    week_entries  = entries.filter(date__range=[week_start, week_end])
    total_hours   = entries.aggregate(t=Sum('hours'))['t'] or 0
    week_hours    = week_entries.aggregate(t=Sum('hours'))['t'] or 0
    billable_hours= entries.filter(is_billable=True).aggregate(t=Sum('hours'))['t'] or 0

    context = {
        'entries':        entries[:50],
        'total_hours':    total_hours,
        'week_hours':     week_hours,
        'billable_hours': billable_hours,
        'tasks':          Task.objects.all(),
        'projects':       Project.objects.all(),
    }
    return render(request, 'core/timetracking/timesheet.html', context)


@login_required
def log_time(request):
    if request.method == 'POST':
        task_id     = request.POST.get('task') or None
        project_id  = request.POST.get('project') or None
        hours       = request.POST.get('hours', 0)
        desc        = request.POST.get('description', '')
        entry_date  = request.POST.get('date') or date.today()
        is_billable = 'is_billable' in request.POST

        if not hours or float(hours) <= 0:
            messages.error(request, 'Please enter valid hours.')
            return redirect('timesheet')

        entry = TimeEntry.objects.create(
            user=request.user,
            task_id=task_id,
            project_id=project_id,
            hours=hours,
            description=desc,
            date=entry_date,
            is_billable=is_billable,
        )
        messages.success(request, f'Logged {hours} hours successfully!')
        return redirect('timesheet')

    return redirect('timesheet')


@login_required
def delete_entry(request, pk):
    entry = get_object_or_404(TimeEntry, pk=pk, user=request.user)
    if request.method == 'POST':
        entry.delete()
        messages.success(request, 'Time entry deleted.')
    return redirect('timesheet')




# ==================================================
# NOTIFICATION
# ==================================================



@login_required
def notification_list(request):
    notifications = Notification.objects.filter(
        recipient=request.user
    ).select_related('sender')

    # Mark all as read when page is opened
    notifications.filter(is_read=False).update(is_read=True)

    context = {
        'notifications': notifications[:50],
        'total': notifications.count(),
    }
    return render(request, 'core/notifications/notification_list.html', context)


@login_required
def notification_count(request):
    """API endpoint — returns unread count for the bell icon"""
    count = Notification.objects.filter(
        recipient=request.user,
        is_read=False
    ).count()
    return JsonResponse({'count': count})


@login_required
def notification_dropdown(request):
    """API endpoint — returns last 8 notifications as HTML"""
    notifications = Notification.objects.filter(
        recipient=request.user
    ).select_related('sender')[:8]

    unread_count = Notification.objects.filter(
        recipient=request.user,
        is_read=False
    ).count()

    return render(request, 'corenotifications/dropdown.html', {
        'notifications': notifications,
        'unread_count': unread_count,
    })


@login_required
@require_POST
def mark_read(request, pk):
    notif = get_object_or_404(Notification, pk=pk, recipient=request.user)
    notif.is_read = True
    notif.save()
    return JsonResponse({'status': 'ok'})


@login_required
@require_POST
def mark_all_read(request):
    Notification.objects.filter(
        recipient=request.user,
        is_read=False
    ).update(is_read=True)
    return JsonResponse({'status': 'ok'})


@login_required
@require_POST
def clear_all(request):
    Notification.objects.filter(recipient=request.user).delete()
    return JsonResponse({'status': 'ok'})


@login_required
def notification_preferences(request):
    prefs = get_or_create_preferences(request.user)

    if request.method == 'POST':
        # In-app preferences
        prefs.task_assigned     = 'task_assigned'     in request.POST
        prefs.task_due          = 'task_due'           in request.POST
        prefs.task_completed    = 'task_completed'     in request.POST
        prefs.project_update    = 'project_update'     in request.POST
        prefs.meeting_reminder  = 'meeting_reminder'   in request.POST
        prefs.meeting_created   = 'meeting_created'    in request.POST
        prefs.document_upload   = 'document_upload'    in request.POST
        # Email preferences
        prefs.email_task_assigned    = 'email_task_assigned'    in request.POST
        prefs.email_task_due         = 'email_task_due'          in request.POST
        prefs.email_meeting_reminder = 'email_meeting_reminder'  in request.POST
        prefs.email_meeting_created  = 'email_meeting_created'   in request.POST
        prefs.save()

        from django.contrib import messages
        messages.success(request, 'Notification preferences saved!')
        return redirect('notification_preferences')

    return render(request, 'core/notifications/preferences.html', {'prefs': prefs})




# ==================================================
# AUDIT
# ==================================================



@admin_required
def audit_log_list(request):
    logs = AuditLog.objects.select_related('user').all()

    action_filter = request.GET.get('action')
    user_filter   = request.GET.get('user')
    model_filter  = request.GET.get('model')

    if action_filter:
        logs = logs.filter(action=action_filter)
    if user_filter:
        logs = logs.filter(user_id=user_filter)
    if model_filter:
        logs = logs.filter(model_name=model_filter)

    context = {
        'logs':       logs[:200],
        'total':      AuditLog.objects.count(),
        'users':      User.objects.all(),
        'models':     AuditLog.objects.values_list('model_name', flat=True).distinct(),
        'selected_action': action_filter or '',
        'selected_user':   user_filter or '',
        'selected_model':  model_filter or '',
    }
    return render(request, 'core/audit/audit_log.html', context)


@admin_required
def export_audit_csv(request):
    import csv
    from django.http import HttpResponse

    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename="nexaops_audit_log.csv"'

    writer = csv.writer(response)
    writer.writerow(['Timestamp', 'User', 'Action', 'Model', 'Object', 'IP Address'])

    logs = AuditLog.objects.select_related('user').all()
    for log in logs:
        writer.writerow([
            log.timestamp.strftime('%Y-%m-%d %H:%M:%S'),
            log.user.email if log.user else 'System',
            log.get_action_display(),
            log.model_name,
            log.object_repr,
            log.ip_address or '',
        ])

    return response




# ==================================================
# API
# ==================================================



class TaskViewSet(viewsets.ModelViewSet):
    queryset = Task.objects.select_related('project', 'assigned_to', 'created_by').all()
    serializer_class = TaskSerializer
    permission_classes = [IsAuthenticated]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['status', 'priority', 'project', 'assigned_to']
    search_fields = ['title', 'description']
    ordering_fields = ['created_at', 'due_date', 'priority']

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user)


class ProjectViewSet(viewsets.ModelViewSet):
    queryset = Project.objects.all()
    serializer_class = ProjectSerializer
    permission_classes = [IsAuthenticated]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter]
    filterset_fields = ['status', 'priority']
    search_fields = ['name', 'description']

    def perform_create(self, serializer):
        serializer.save(owner=self.request.user)


class EmployeeViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Employee.objects.select_related('user', 'department').all()
    serializer_class = EmployeeSerializer
    permission_classes = [IsAuthenticated]
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ['status', 'department']


class DepartmentViewSet(viewsets.ModelViewSet):
    queryset = Department.objects.all()
    serializer_class = DepartmentSerializer
    permission_classes = [IsAuthenticated]


class MeetingViewSet(viewsets.ModelViewSet):
    queryset = Meeting.objects.select_related('organizer').all()
    serializer_class = MeetingSerializer
    permission_classes = [IsAuthenticated]
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ['status']

    def perform_create(self, serializer):
        meeting = serializer.save(organizer=self.request.user)
        from .google_calendar import sync_meeting_to_google
        sync_meeting_to_google(meeting)

    def perform_update(self, serializer):
        meeting = serializer.save()
        from .google_calendar import sync_meeting_to_google
        sync_meeting_to_google(meeting)

    def perform_destroy(self, instance):
        from .google_calendar import delete_meeting_from_google
        delete_meeting_from_google(instance)
        instance.delete()


class DocumentViewSet(viewsets.ModelViewSet):
    queryset = Document.objects.select_related('uploaded_by').all()
    serializer_class = DocumentSerializer
    permission_classes = [IsAuthenticated]
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ['category']

    def perform_create(self, serializer):
        serializer.save(uploaded_by=self.request.user)

    def get_serializer_context(self):
        return {'request': self.request}


# ---------------------Audit Log-------------------------------

@login_required
def audit_log_list(request):
    from .models import AuditLog
    logs = AuditLog.objects.select_related('user').order_by('-timestamp')[:200]
    return render(request, 'core/audit/audit_log.html', {'logs': logs})


@login_required
def export_audit_csv(request):
    import csv
    from django.http import HttpResponse
    from .models import AuditLog

    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename="audit_log.csv"'
    writer = csv.writer(response)
    writer.writerow(['User', 'Action', 'Model', 'Object', 'IP Address', 'Timestamp'])
    for log in AuditLog.objects.select_related('user').order_by('-timestamp')[:500]:
        writer.writerow([
            getattr(log.user, 'email', ''),
            log.action,
            log.model_name,
            log.object_repr,
            log.ip_address or '',
            log.timestamp,
        ])
    return response




# ==================================================
# ONBOARDING
# ==================================================
  

@login_required
def onboarding_wizard(request):
    if request.user.has_completed_onboarding:
        return redirect('dashboard_home')

    step = int(request.GET.get('step', 1))
    context = {'step': step}
    return render(request, 'onboarding/wizard.html', context)


@login_required
def onboarding_step1(request):
    """Step 1: Update name and job title"""
    if request.method == 'POST':
        request.user.first_name = request.POST.get('first_name', '')
        request.user.last_name  = request.POST.get('last_name', '')
        request.user.job_title  = request.POST.get('job_title', '')
        request.user.save()
        return redirect('/onboarding/?step=2')
    return redirect('onboarding_wizard')


@login_required
def onboarding_step2(request):
    """Step 2: Invite team member (optional)"""
    if request.method == 'POST':
        email = request.POST.get('email', '').strip()
        if email:
            try:
                from invites.models import Invite
                from invites.views import send_invite
                if not Invite.objects.filter(email=email).exists():
                    Invite.objects.create(email=email, role='employee', invited_by=request.user)
                    messages.success(request, f'Invite sent to {email}')
            except Exception:
                pass
        return redirect('/onboarding/?step=3')
    return redirect('onboarding_wizard')


@login_required
def onboarding_step3(request):
    """Step 3: Create first project"""
    if request.method == 'POST':
        name = request.POST.get('project_name', '').strip()
        if name:
            project = Project.objects.create(
                name=name,
                description=request.POST.get('project_description', ''),
                status='planning',
                priority='medium',
                owner=request.user,
            )
            request.session['onboarding_project_id'] = project.pk
        return redirect('/onboarding/?step=4')
    return redirect('onboarding_wizard')


@login_required
def onboarding_step4(request):
    """Step 4: Create first task"""
    if request.method == 'POST':
        title = request.POST.get('task_title', '').strip()
        if title:
            project_id = request.session.get('onboarding_project_id')
            Task.objects.create(
                title=title,
                status='todo',
                priority='medium',
                project_id=project_id,
                assigned_to=request.user,
                created_by=request.user,
            )
        request.user.has_completed_onboarding = True
        request.user.save()
        messages.success(request, 'Welcome to NexaOps! Your workspace is ready.')
        return redirect('dashboard_home')
    return redirect('onboarding_wizard')


@login_required
def skip_onboarding(request):
    request.user.has_completed_onboarding = True
    request.user.save()
    return redirect('dashboard_home')




# ==================================================
# SLACK
# ==================================================
      


@login_required
def slack_settings_page(request):
    settings_obj, _ = SlackSettings.objects.get_or_create(user=request.user)

    if request.method == 'POST':
        settings_obj.channel_id      = request.POST.get('channel_id', '').strip()
        settings_obj.channel_name    = request.POST.get('channel_name', '').strip()
        settings_obj.is_enabled      = 'is_enabled' in request.POST
        settings_obj.notify_tasks    = 'notify_tasks' in request.POST
        settings_obj.notify_meetings = 'notify_meetings' in request.POST
        settings_obj.save()
        messages.success(request, 'Slack settings saved!')
        return redirect('slack_settings_page')

    return render(request, 'core/slack_integration/settings.html', {'settings': settings_obj})


@login_required
def test_slack(request):
    if request.method == 'POST':
        from .utils import send_slack_message
        settings_obj, _ = SlackSettings.objects.get_or_create(user=request.user)
        if settings_obj.channel_id:
            ok = send_slack_message(settings_obj.channel_id, ':wave: This is a test message from NexaOps!')
            if ok:
                messages.success(request, 'Test message sent! Check your Slack channel.')
            else:
                messages.error(request, 'Failed to send. Check your Slack token and channel ID.')
        else:
            messages.error(request, 'Please set a channel ID first.')
    return redirect('slack_settings_page')




# ==================================================
# AI
# ==================================================
       


@login_required
def assistant(request):
    quick_prompts = []  # We handle these in the template directly
    return render(request, 'ai/assistant.html', {'quick_prompts': quick_prompts})


@login_required
def chat(request):
    if request.method != 'POST':
        return JsonResponse({'error': 'POST required'}, status=405)

    try:
        data       = json.loads(request.body)
        user_msg   = data.get('message', '').strip()
        history    = data.get('history', [])

        if not user_msg:
            return JsonResponse({'error': 'Empty message'}, status=400)

        # Build messages for OpenAI
        messages = [
            {
                "role": "system",
                "content": (
                    "You are NexaOps AI Assistant — a smart, helpful business operations assistant. "
                    "You help teams with tasks, projects, meetings, emails, reports, and general business questions. "
                    "Be concise, professional, and practical. Format responses clearly using bullet points or numbered lists when appropriate."
                )
            }
        ]

        # Add conversation history (last 10 messages)
        for msg in history[-10:]:
            messages.append({
                "role": msg.get("role", "user"),
                "content": msg.get("content", "")
            })

        # Add current message
        messages.append({"role": "user", "content": user_msg})

        response = g4f.ChatCompletion.create(
            model=g4f.models.default,
            messages=messages,
        )

        reply = response
        return JsonResponse({'reply': reply})

    except Exception as e:
        return JsonResponse({'error': 'Service is currently busy or unavailable. Please try again in a few moments.'}, status=500)


@login_required
def email_writer(request):
    result = None
    if request.method == 'POST':
        purpose   = request.POST.get('purpose', '')
        recipient = request.POST.get('recipient', '')
        tone      = request.POST.get('tone', 'professional')
        details   = request.POST.get('details', '')

        prompt = (
            f"Write a {tone} business email.\n"
            f"Purpose: {purpose}\n"
            f"Recipient: {recipient}\n"
            f"Key details: {details}\n\n"
            f"Write a complete email with subject line, greeting, body, and sign-off. "
            f"Format: start with 'Subject: ...' on the first line."
        )

        try:
            response = g4f.ChatCompletion.create(
                model=g4f.models.default,
                messages=[
                    {"role": "system", "content": "You are a professional business email writer."},
                    {"role": "user",   "content": prompt}
                ]
            )
            result = response
        except Exception as e:
            result = "We're experiencing high demand right now or a service disruption. Please try again in a few moments."

    return render(request, 'ai/email_writer.html', {'result': result})


@login_required
def task_generator(request):
    result = None
    if request.method == 'POST':
        goal    = request.POST.get('goal', '')
        context = request.POST.get('context', '')

        prompt = (
            f"Break down this business goal into specific, actionable tasks.\n"
            f"Goal: {goal}\n"
            f"Context: {context}\n\n"
            f"Return a numbered list of 5-8 specific tasks. "
            f"For each task include: task name, priority (High/Medium/Low), and estimated time."
        )

        try:
            response = g4f.ChatCompletion.create(
                model=g4f.models.default,
                messages=[
                    {"role": "system", "content": "You are a professional project manager who breaks down goals into actionable tasks."},
                    {"role": "user",   "content": prompt}
                ]
            )
            result = response
        except Exception as e:
            result = "We're experiencing high demand right now or a service disruption. Please try again in a few moments."

    return render(request, 'ai/task_generator.html', {'result': result})


@login_required
def summarize_doc(request, doc_id):
    document = get_object_or_404(Document, pk=doc_id)

    if request.method == 'POST':
        try:
            # Read up to 3000 chars from the document description as sample
            content = document.description or document.title

            response = g4f.ChatCompletion.create(
                model=g4f.models.default,
                messages=[
                    {"role": "system", "content": "You are a document analyst. Summarize business documents clearly and concisely."},
                    {"role": "user",   "content": f"Summarize this document:\nTitle: {document.title}\nContent: {content}"}
                ]
            )
            summary = response
            document.ai_summary = summary
            document.save()
            return JsonResponse({'summary': summary})
        except Exception as e:
            return JsonResponse({'error': "We're experiencing high demand right now. Please try again in a few moments."}, status=500)

    return JsonResponse({'error': 'POST required'}, status=405)


@login_required
def daily_standup(request):
    if request.method != 'POST':
        return JsonResponse({'error': 'POST required'}, status=405)

    try:
        from django.utils import timezone
        from datetime import timedelta
        from core.models import Task

        today     = timezone.now().date()
        yesterday = today - timedelta(days=1)

        # Gather real data for this user
        done_yesterday  = Task.objects.filter(
            assigned_to=request.user,
            status='done',
            updated_at__date=yesterday
        )
        today_tasks     = Task.objects.filter(
            assigned_to=request.user,
            status__in=['todo', 'in_progress'],
            due_date=today
        )
        overdue_tasks   = Task.objects.filter(
            assigned_to=request.user,
            status__in=['todo', 'in_progress'],
            due_date__lt=today
        )
        in_progress     = Task.objects.filter(
            assigned_to=request.user,
            status='in_progress'
        )

        # Build prompt with real data
        done_list     = '\n'.join([f'- {t.title}' for t in done_yesterday]) or 'None recorded'
        today_list    = '\n'.join([f'- {t.title} (due today)' for t in today_tasks]) or 'No tasks due today'
        inprog_list   = '\n'.join([f'- {t.title}' for t in in_progress]) or 'None'
        overdue_list  = '\n'.join([f'- {t.title} (overdue)' for t in overdue_tasks]) or 'None'

        prompt = f"""Generate a professional daily standup update for {request.user.get_full_name() or request.user.email}.

Today is {today.strftime('%A, %B %d, %Y')}.

Data from their task management system:

COMPLETED YESTERDAY:
{done_list}

CURRENTLY IN PROGRESS:
{inprog_list}

DUE TODAY:
{today_list}

OVERDUE TASKS:
{overdue_list}

Write a concise standup in this format:
✅ Yesterday: (what was completed)
🔄 Today: (what will be worked on)
🚧 Blockers: (any blockers or risks, based on overdue tasks)

Keep it professional, first-person, under 100 words. If no data exists in a section, write a sensible default."""

        response = client.messages.create(
            model='claude-haiku-4-5-20251001',
            max_tokens=400,
            system="You are a professional project manager assistant. Write concise, professional daily standup updates.",
            messages=[{'role': 'user', 'content': prompt}],
        )
        standup = response.content[0].text
        return JsonResponse({'standup': standup, 'date': today.strftime('%B %d, %Y')})

    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)

@login_required
def smart_search(request):
    query   = request.GET.get('q', '').strip()
    results = []
    ai_interpretation = ''

    if query:
        try:
            from core.models import Task, Project
            from core.models import Employee
            from core.models import Meeting
            from core.models import Document

            # Ask AI to interpret the query
            prompt = f"""The user searched for: "{query}"

Extract search filters from this natural language query. Return ONLY a JSON object with these fields:
{{
  "keywords": "main search term",
  "status": "todo|in_progress|review|done|null",
  "priority": "low|medium|high|critical|null",
  "type": "task|project|employee|meeting|document|all",
  "overdue": true|false|null
}}

Examples:
"overdue high priority tasks" → {{"keywords":"","status":null,"priority":"high","type":"task","overdue":true}}
"completed tasks for Ahmed" → {{"keywords":"Ahmed","status":"done","priority":null,"type":"task","overdue":false}}
"marketing project" → {{"keywords":"marketing","status":null,"priority":null,"type":"project","overdue":null}}
"""
            ai_response = client.messages.create(
                model='claude-haiku-4-5-20251001',
                max_tokens=200,
                system="Return only valid JSON, no explanation, no markdown.",
                messages=[{'role': 'user', 'content': prompt}],
            )

            import json as jsonlib
            raw = ai_response.content[0].text.strip()
            # Clean any markdown
            raw = raw.replace('```json', '').replace('```', '').strip()
            filters = jsonlib.loads(raw)

            keywords  = filters.get('keywords', '')
            f_status  = filters.get('status')
            f_priority= filters.get('priority')
            f_type    = filters.get('type', 'all')
            f_overdue = filters.get('overdue')

            from django.utils import timezone
            today = timezone.now().date()

            # Search Tasks
            if f_type in ['task', 'all']:
                tasks_qs = Task.objects.select_related('project', 'assigned_to').all()
                if keywords:
                    tasks_qs = tasks_qs.filter(title__icontains=keywords) | \
                               tasks_qs.filter(assigned_to__first_name__icontains=keywords) | \
                               tasks_qs.filter(assigned_to__last_name__icontains=keywords)
                if f_status:
                    tasks_qs = tasks_qs.filter(status=f_status)
                if f_priority:
                    tasks_qs = tasks_qs.filter(priority=f_priority)
                if f_overdue:
                    tasks_qs = tasks_qs.filter(due_date__lt=today, status__in=['todo','in_progress','review'])
                for t in tasks_qs.distinct()[:8]:
                    results.append({
                        'type':     'task',
                        'icon':     'fa-list-check',
                        'color':    'indigo',
                        'title':    t.title,
                        'subtitle': f'{t.get_status_display()} · {t.get_priority_display()} priority',
                        'url':      f'/tasks/{t.pk}/',
                        'badge':    t.get_status_display(),
                    })

            # Search Projects
            if f_type in ['project', 'all']:
                proj_qs = Project.objects.all()
                if keywords:
                    proj_qs = proj_qs.filter(name__icontains=keywords) | \
                              proj_qs.filter(description__icontains=keywords)
                if f_status:
                    proj_qs = proj_qs.filter(status=f_status)
                for p in proj_qs.distinct()[:5]:
                    results.append({
                        'type':     'project',
                        'icon':     'fa-diagram-project',
                        'color':    'violet',
                        'title':    p.name,
                        'subtitle': f'{p.get_status_display()} · {p.tasks.count()} tasks',
                        'url':      f'/projects/{p.pk}/',
                        'badge':    p.get_status_display(),
                    })

            # Search Employees
            if f_type in ['employee', 'all'] and keywords:
                emp_qs = Employee.objects.select_related('user', 'department').filter(
                    user__first_name__icontains=keywords
                ) | Employee.objects.filter(
                    user__last_name__icontains=keywords
                ) | Employee.objects.filter(
                    user__email__icontains=keywords
                )
                for e in emp_qs.distinct()[:5]:
                    results.append({
                        'type':     'employee',
                        'icon':     'fa-user',
                        'color':    'emerald',
                        'title':    e.user.get_full_name() or e.user.email,
                        'subtitle': f'{e.user.job_title or "Employee"} · {e.department.name if e.department else "No dept"}',
                        'url':      f'/employees/{e.pk}/',
                        'badge':    e.get_status_display(),
                    })

            # Search Documents
            if f_type in ['document', 'all'] and keywords:
                doc_qs = Document.objects.filter(title__icontains=keywords)[:5]
                for d in doc_qs:
                    results.append({
                        'type':     'document',
                        'icon':     'fa-file',
                        'color':    'amber',
                        'title':    d.title,
                        'subtitle': f'{d.get_category_display()} · {d.get_file_size()}',
                        'url':      '/documents/',
                        'badge':    d.get_category_display(),
                    })

            # Generate summary
            count = len(results)
            ai_interpretation = f'Found {count} result{"s" if count != 1 else ""} for "{query}"'

        except Exception as e:
            ai_interpretation = f'Search error: {str(e)}'

    return render(request, 'ai/search.html', {
        'query':             query,
        'results':           results,
        'ai_interpretation': ai_interpretation,
    })


@login_required
def performance_review(request, employee_id):
    if request.method != 'POST':
        return JsonResponse({'error': 'POST required'}, status=405)

    try:
        from core.models import Employee
        from core.models import Task
        from django.db.models import Count, Q

        employee = Employee.objects.select_related('user', 'department').get(pk=employee_id)
        user     = employee.user

        # Gather performance data
        total_assigned  = Task.objects.filter(assigned_to=user).count()
        completed       = Task.objects.filter(assigned_to=user, status='done').count()
        overdue         = Task.objects.filter(
            assigned_to=user,
            status__in=['todo', 'in_progress'],
            due_date__lt=__import__('datetime').date.today()
        ).count()
        in_progress     = Task.objects.filter(assigned_to=user, status='in_progress').count()
        high_priority   = Task.objects.filter(assigned_to=user, priority__in=['high', 'critical']).count()
        projects_count  = user.projects.count()

        completion_rate = round((completed / total_assigned * 100) if total_assigned > 0 else 0)

        recent_tasks = Task.objects.filter(assigned_to=user, status='done').order_by('-updated_at')[:5]
        recent_list  = '\n'.join([f'- {t.title}' for t in recent_tasks]) or 'None'

        prompt = f"""Generate a professional employee performance review for:

Employee: {user.get_full_name() or user.email}
Job Title: {user.job_title or 'Team Member'}
Department: {employee.department.name if employee.department else 'General'}

Performance Data:
- Total tasks assigned: {total_assigned}
- Tasks completed: {completed} ({completion_rate}% completion rate)
- Currently in progress: {in_progress}
- Overdue tasks: {overdue}
- High/critical priority tasks handled: {high_priority}
- Projects involved in: {projects_count}

Recent completed work:
{recent_list}

Write a balanced, professional performance review with these sections:
1. **Overall Performance Summary** (2-3 sentences)
2. **Key Strengths** (3 bullet points)
3. **Areas for Improvement** (2 bullet points)
4. **Recommendations** (2 bullet points)

Be specific, constructive, and professional. Base insights on the data provided."""

        response = client.messages.create(
            model='claude-haiku-4-5-20251001',
            max_tokens=600,
            system="You are an experienced HR manager writing professional performance reviews.",
            messages=[{'role': 'user', 'content': prompt}],
        )
        review = response.content[0].text
        return JsonResponse({
            'review': review,
            'employee': user.get_full_name() or user.email,
            'completion_rate': completion_rate,
            'completed': completed,
            'total': total_assigned,
        })

    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)


@login_required
def risk_detector(request):
    if request.method != 'POST':
        return JsonResponse({'error': 'POST required'}, status=405)

    try:
        from core.models import Task, Project
        from core.models import Employee
        from django.utils import timezone
        from datetime import timedelta

        today = timezone.now().date()
        risks = []

        # Risk 1: Overdue tasks
        overdue_tasks = Task.objects.filter(
            due_date__lt=today,
            status__in=['todo', 'in_progress', 'review']
        ).select_related('assigned_to', 'project')[:10]

        for task in overdue_tasks:
            days_overdue = (today - task.due_date).days
            risks.append({
                'level':   'high' if days_overdue > 3 else 'medium',
                'type':    'task_overdue',
                'title':   f'Task overdue by {days_overdue} day{"s" if days_overdue != 1 else ""}',
                'detail':  task.title,
                'assignee':task.assigned_to.get_full_name() if task.assigned_to else 'Unassigned',
                'action':  f'/tasks/{task.pk}/edit/',
                'action_label': 'Update task',
            })

        # Risk 2: Projects with no activity in 7+ days
        stale_cutoff = timezone.now() - timedelta(days=7)
        stale_projects = Project.objects.filter(
            status='active',
            updated_at__lt=stale_cutoff
        )[:5]

        for proj in stale_projects:
            days_stale = (timezone.now() - proj.updated_at).days
            risks.append({
                'level':   'medium',
                'type':    'project_stale',
                'title':   f'No activity for {days_stale} days',
                'detail':  proj.name,
                'assignee':'Project owner: ' + (proj.owner.get_full_name() or proj.owner.email),
                'action':  f'/projects/{proj.pk}/',
                'action_label': 'View project',
            })

        # Risk 3: Critical tasks with no assignee
        unassigned_critical = Task.objects.filter(
            priority__in=['critical', 'high'],
            assigned_to=None,
            status__in=['todo', 'in_progress']
        )[:5]

        for task in unassigned_critical:
            risks.append({
                'level':   'high',
                'type':    'unassigned_critical',
                'title':   f'{task.get_priority_display()} task unassigned',
                'detail':  task.title,
                'assignee':'No one assigned',
                'action':  f'/tasks/{task.pk}/edit/',
                'action_label': 'Assign now',
            })

        # Risk 4: Employees with no tasks
        from django.db.models import Count
        idle_employees = Employee.objects.filter(
            status='active'
        ).annotate(
            active_tasks=Count('user__assigned_tasks', filter=__import__('django.db.models', fromlist=['Q']).Q(user__assigned_tasks__status__in=['todo','in_progress']))
        ).filter(active_tasks=0)[:5]

        for emp in idle_employees:
            risks.append({
                'level':   'low',
                'type':    'idle_employee',
                'title':   'Employee has no active tasks',
                'detail':  emp.user.get_full_name() or emp.user.email,
                'assignee':emp.user.job_title or 'Team member',
                'action':  f'/employees/{emp.pk}/',
                'action_label': 'View profile',
            })

        # Generate AI summary
        risk_count   = len(risks)
        high_count   = sum(1 for r in risks if r['level'] == 'high')
        medium_count = sum(1 for r in risks if r['level'] == 'medium')

        if risk_count == 0:
            ai_summary = "✅ No risks detected! Your workspace is in great shape. All tasks are on track and projects are active."
        else:
            summary_prompt = f"""Analyze these business risks and write a 2-sentence executive summary:
- Total risks: {risk_count}
- High severity: {high_count}
- Medium severity: {medium_count}
- Types: {', '.join(set(r['type'] for r in risks))}

Be direct and actionable. Start with the most critical issue."""

            summary_response = client.messages.create(
                model='claude-haiku-4-5-20251001',
                max_tokens=150,
                system="You are a business analyst. Be concise and direct.",
                messages=[{'role': 'user', 'content': summary_prompt}],
            )
            ai_summary = summary_response.content[0].text

        return JsonResponse({
            'risks':      risks,
            'count':      risk_count,
            'high':       high_count,
            'medium':     medium_count,
            'ai_summary': ai_summary,
        })

    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)


@login_required
def agenda_builder(request):
    result = None
    if request.method == 'POST':
        goal      = request.POST.get('goal', '')
        duration  = request.POST.get('duration', '60')
        attendees = request.POST.get('attendees', '')
        context_  = request.POST.get('context', '')

        prompt = f"""Create a professional meeting agenda.

Meeting Goal: {goal}
Duration: {duration} minutes
Attendees: {attendees or 'Team members'}
Additional context: {context_ or 'Standard team meeting'}

Generate a detailed meeting agenda with:
1. Meeting title
2. Time-boxed agenda items (with minutes allocated)
3. Owner for each item
4. Expected outcome per item
5. Pre-read materials if needed
6. Action items section at the end

Format clearly with timing like:
[0:00-0:05] Welcome & Objectives (5 min) — Facilitator
[0:05-0:20] ...

Total must equal {duration} minutes exactly."""

        try:
            response = client.messages.create(
                model='claude-haiku-4-5-20251001',
                max_tokens=600,
                system="You are a professional meeting facilitator. Create clear, time-boxed meeting agendas.",
                messages=[{'role': 'user', 'content': prompt}],
            )
            result = response.content[0].text
        except Exception as e:
            result = f"Error: {str(e)}"

    return render(request, 'ai/agenda_builder.html', {'result': result})

@login_required
def proposal_writer(request):
    from core.models import Project
    projects = Project.objects.all()
    result   = None

    if request.method == 'POST':
        project_id   = request.POST.get('project') or None
        client_name  = request.POST.get('client_name', '')
        budget        = request.POST.get('budget', '')
        timeline      = request.POST.get('timeline', '')
        extra_notes   = request.POST.get('notes', '')

        project_info = ''
        if project_id:
            try:
                proj = Project.objects.get(pk=project_id)
                task_list = '\n'.join([f'- {t.title}' for t in proj.tasks.all()[:10]])
                project_info = f"""
Project: {proj.name}
Description: {proj.description or 'Not specified'}
Status: {proj.get_status_display()}
Priority: {proj.get_priority_display()}
Start Date: {proj.start_date or 'TBD'}
End Date: {proj.end_date or 'TBD'}
Tasks:
{task_list or 'No tasks yet'}"""
            except Exception:
                pass

        prompt = f"""Write a professional client proposal for the following:

Client: {client_name or 'Valued Client'}
Budget: {budget or 'To be discussed'}
Timeline: {timeline or 'To be discussed'}
{project_info}
Additional Notes: {extra_notes or 'None'}

Write a complete professional proposal with:
1. **Executive Summary** — Brief overview of what you will deliver
2. **Project Scope** — What is included and what is not
3. **Deliverables** — Specific outputs with clear descriptions
4. **Timeline** — Phased approach with milestones
5. **Investment** — Pricing breakdown
6. **Terms & Conditions** — Brief standard terms
7. **Next Steps** — Clear call to action

Use professional business language. Format with clear sections and bullet points where appropriate."""

        try:
            response = client.messages.create(
                model='claude-haiku-4-5-20251001',
                max_tokens=1000,
                system="You are a professional business consultant writing client proposals. Be persuasive, clear, and professional.",
                messages=[{'role': 'user', 'content': prompt}],
            )
            result = response.content[0].text
        except Exception as e:
            result = f"Error: {str(e)}"

    return render(request, 'ai/proposal_writer.html', {
        'projects': projects,
        'result':   result,
    })


# ============================================================
# ORGANIZATIONAL HIERARCHY & ROLE MANAGEMENT
# ============================================================

@team_lead_required
def hierarchy_management(request):
    """Display the organizational hierarchy and allow CTO to manage roles & reporting lines."""
    user = request.user
    if user.is_cto():
        ctos = User.objects.filter(Q(role__in=['cto', 'admin']) | Q(is_superuser=True)).distinct()
        project_managers = User.objects.filter(role__in=['project_manager', 'manager']).select_related('reports_to')
        team_leads = User.objects.filter(role='team_lead').select_related('reports_to')
        employees = User.objects.filter(role='employee').select_related('reports_to')
        all_users = User.objects.all().select_related('reports_to').order_by('role', 'first_name', 'email')
    elif user.is_project_manager():
        ctos = User.objects.none()
        project_managers = User.objects.filter(pk=user.pk)
        team_leads = user.direct_reports.filter(role='team_lead').select_related('reports_to')
        tl_ids = list(team_leads.values_list('id', flat=True))
        employees = User.objects.filter(Q(reports_to=user) | Q(reports_to_id__in=tl_ids), role='employee').select_related('reports_to')
        all_users = User.objects.filter(Q(pk=user.pk) | Q(pk__in=user.get_subordinates().values_list('id', flat=True)))
    else:
        ctos = User.objects.none()
        project_managers = User.objects.none()
        team_leads = User.objects.filter(pk=user.pk)
        employees = user.direct_reports.filter(role='employee').select_related('reports_to')
        all_users = User.objects.filter(Q(pk=user.pk) | Q(pk__in=employees.values_list('id', flat=True)))

    context = {
        'ctos': ctos,
        'project_managers': project_managers,
        'team_leads': team_leads,
        'employees': employees,
        'all_users': all_users,
        'can_manage_hierarchy': user.can_manage_hierarchy(),
        'role_choices': [
            ('cto', 'CTO (Executive)'),
            ('project_manager', 'Project Manager'),
            ('team_lead', 'Team Lead'),
            ('employee', 'Employee'),
        ],
    }
    return render(request, 'core/hierarchy/hierarchy.html', context)


@cto_required
@require_POST
def assign_role_member(request):
    """Create a new user with a hierarchy role or update an existing user's role & supervisor."""
    action = request.POST.get('action', 'create')
    role = request.POST.get('role', 'employee')
    reports_to_id = request.POST.get('reports_to')
    reports_to = User.objects.filter(pk=reports_to_id).first() if reports_to_id else None

    if action == 'update':
        target_id = request.POST.get('user_id')
        target_user = get_object_or_404(User, pk=target_id)
        target_user.role = role
        target_user.reports_to = reports_to
        target_user.save()
        log_action(request, 'update', 'User', f"{target_user.email} -> {role}", target_user.pk)
        messages.success(request, f"Updated {target_user.get_full_name()} to {target_user.get_role_display()}.")
        return redirect('hierarchy_management')

    # Create new user
    email = (request.POST.get('email') or '').strip().lower()
    first_name = (request.POST.get('first_name') or '').strip()
    last_name = (request.POST.get('last_name') or '').strip()
    job_title = (request.POST.get('job_title') or '').strip()
    password = request.POST.get('password') or 'NexaOps@123'

    if not email:
        messages.error(request, 'Email is required to create a user.')
        return redirect('hierarchy_management')

    if User.objects.filter(email=email).exists():
        messages.error(request, f'A user with email {email} already exists.')
        return redirect('hierarchy_management')

    username = email.split('@')[0]
    base_username = username
    counter = 1
    while User.objects.filter(username=username).exists():
        username = f"{base_username}{counter}"
        counter += 1

    new_user = User.objects.create_user(
        username=username,
        email=email,
        password=password,
        first_name=first_name,
        last_name=last_name,
        job_title=job_title,
        role=role,
        reports_to=reports_to,
        has_completed_onboarding=True,
    )
    Employee.objects.get_or_create(
        user=new_user,
        defaults={'employee_id': f'EMP-{new_user.pk:04d}', 'status': 'active'}
    )
    log_action(request, 'create', 'User', f"{new_user.email} ({role})", new_user.pk)
    messages.success(request, f"Created {new_user.get_full_name()} as {new_user.get_role_display()}.")
    return redirect('hierarchy_management')


@cto_required
def workforce_directory(request):
    """Dedicated page for CTO/Admin showing personal & role data of all working people."""
    role_filter = request.GET.get('role', 'all')
    search_q = (request.GET.get('q') or '').strip()

    members = User.objects.select_related('reports_to', 'employee_profile__department').order_by(
        'role', 'first_name', 'email'
    )

    if role_filter == 'cto':
        members = members.filter(Q(role__in=['cto', 'admin']) | Q(is_superuser=True)).distinct()
    elif role_filter == 'project_manager':
        members = members.filter(role__in=['project_manager', 'manager'])
    elif role_filter == 'team_lead':
        members = members.filter(role='team_lead')
    elif role_filter == 'employee':
        members = members.filter(role='employee')

    if search_q:
        members = members.filter(
            Q(first_name__icontains=search_q) |
            Q(last_name__icontains=search_q) |
            Q(email__icontains=search_q) |
            Q(phone__icontains=search_q) |
            Q(job_title__icontains=search_q)
        )

    context = {
        'members': members,
        'role_filter': role_filter,
        'search_q': search_q,
        'total_count': User.objects.count(),
        'cto_count': User.objects.filter(Q(role__in=['cto', 'admin']) | Q(is_superuser=True)).distinct().count(),
        'pm_count': User.objects.filter(role__in=['project_manager', 'manager']).count(),
        'tl_count': User.objects.filter(role='team_lead').count(),
        'emp_count': User.objects.filter(role='employee').count(),
    }
    return render(request, 'core/hierarchy/workforce_directory.html', context)


@cto_required
@require_POST
def edit_role_member(request, pk):
    """Edit a user's personal details, role, and reporting supervisor (CTO/Admin only)."""
    target_user = get_object_or_404(User, pk=pk)
    email = (request.POST.get('email') or '').strip().lower()
    if email and email != target_user.email and User.objects.filter(email=email).exclude(pk=pk).exists():
        messages.error(request, f'Another user with email {email} already exists.')
        return redirect('hierarchy_management')

    if email:
        target_user.email = email
    target_user.first_name = (request.POST.get('first_name') or '').strip()
    target_user.last_name = (request.POST.get('last_name') or '').strip()
    target_user.phone = (request.POST.get('phone') or '').strip()
    target_user.job_title = (request.POST.get('job_title') or '').strip()
    target_user.role = request.POST.get('role', target_user.role)
    reports_to_id = request.POST.get('reports_to')
    target_user.reports_to = User.objects.filter(pk=reports_to_id).exclude(pk=pk).first() if reports_to_id else None
    target_user.save()

    log_action(request, 'update', 'User', f"Edited {target_user.email}", target_user.pk)
    messages.success(request, f"Updated {target_user.get_full_name()}'s details.")
    return redirect('hierarchy_management')


@cto_required
@require_POST
def toggle_user_active(request, pk):
    """Activate or deactivate a user and sync their Employee status (CTO/Admin only)."""
    target_user = get_object_or_404(User, pk=pk)
    if target_user.pk == request.user.pk:
        messages.error(request, 'You cannot deactivate your own account.')
        return redirect('hierarchy_management')

    target_user.is_active = not target_user.is_active
    target_user.save(update_fields=['is_active'])

    if hasattr(target_user, 'employee_profile'):
        target_user.employee_profile.status = 'active' if target_user.is_active else 'inactive'
        target_user.employee_profile.save(update_fields=['status'])

    state_label = 'activated' if target_user.is_active else 'deactivated'
    log_action(request, 'update', 'User', f"{state_label} {target_user.email}", target_user.pk)
    messages.success(request, f"{target_user.get_full_name()} has been {state_label}.")
    return redirect('hierarchy_management')


@cto_required
@require_POST
def delete_role_member(request, pk):
    """Delete a user from the system (CTO/Admin only)."""
    target_user = get_object_or_404(User, pk=pk)
    if target_user.pk == request.user.pk:
        messages.error(request, 'You cannot delete your own account.')
        return redirect('hierarchy_management')

    name = target_user.get_full_name()
    email = target_user.email
    target_user.delete()
    log_action(request, 'delete', 'User', f"Deleted {email}", pk)
    messages.success(request, f"Deleted {name} ({email}).")
    return redirect('hierarchy_management')
