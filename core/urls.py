from django.urls import include, path
from rest_framework.routers import DefaultRouter

from . import views


router = DefaultRouter()
router.register('tasks', views.TaskViewSet, basename='task')
router.register('projects', views.ProjectViewSet, basename='project')
router.register('employees', views.EmployeeViewSet, basename='employee')
router.register('departments', views.DepartmentViewSet, basename='department')
router.register('meetings', views.MeetingViewSet, basename='meeting')
router.register('documents', views.DocumentViewSet, basename='document')

urlpatterns = [
    path('accounts/profile/',          views.profile,         name='profile'),
    path('accounts/profile/edit/',     views.profile_edit,    name='profile_edit'),
    path('accounts/profile/password/', views.change_password, name='change_password'),
    
    path('accounts/api-settings/', views.api_settings, name='api_settings'),
    path('accounts/api-settings/regenerate/', views.regenerate_token, name='regenerate_token'),
    path('accounts/', include('allauth.urls')),

    path('analytics/',              views.analytics_dashboard, name='analytics_dashboard'),
    path('analytics/ai-report/',    views.ai_monthly_report,   name='ai_monthly_report'),

    #---------------DASHBOARD------------------>
    
    path('dashboard/', views.home, name='dashboard_home'),
    path('dashboard/calendar/', views.calendar_view, name='dashboard_calendar'),
    path('calendar/', views.calendar_view, name='calendar_view'),

    #---------------LANDING------------------>
    path('',        views.landing_home,    name='landing_home'),
    path('about/',  views.landing_about,   name='landing_about'),
    path('contact/',views.landing_contact, name='landing_contact'),

    #---------------TASKS------------------>
    path('tasks/',              views.task_list,   name='task_list'),
    path('tasks/create/',       views.task_create, name='task_create'),
    path('tasks/<int:pk>/',     views.task_detail, name='task_detail'),
    path('tasks/<int:pk>/edit/',   views.task_edit,   name='task_edit'),
    path('tasks/<int:pk>/delete/', views.task_delete, name='task_delete'),
    path('tasks/kanban/',         views.kanban_board,       name='kanban_board'),
    path('tasks/<int:pk>/status/',views.task_update_status,name='task_update_status'),
    path('tasks/<int:task_pk>/comment/',          views.add_comment,    name='add_comment'),
    path('tasks/comment/<int:pk>/delete/',        views.delete_comment, name='delete_comment'),
    path('tasks/export/excel/', views.export_tasks_excel, name='export_tasks_excel'),
    path('tasks/export/pdf/',   views.export_tasks_pdf,   name='export_tasks_pdf'),


    #----------------EMPLOYEES------------------>
    path('employees/',                       views.employee_list,     name='employee_list'),
    path('employees/create/',                 views.employee_create,   name='employee_create'),
    path('employees/<int:pk>/',               views.employee_detail,   name='employee_detail'),
    path('employees/<int:pk>/edit/',          views.employee_edit,     name='employee_edit'),
    path('employees/<int:pk>/delete/',        views.employee_delete,   name='employee_delete'),
    path('employees/departments/',            views.department_list,   name='department_list'),
    path('employees/departments/create/',     views.department_create, name='department_create'),
    path('employees/departments/<int:pk>/delete/', views.department_delete, name='department_delete'),


    #----------------MEETINGS------------------>
    path('meetings/',                        views.meeting_list,      name='meeting_list'),
    path('meetings/create/',                 views.meeting_create,    name='meeting_create'),
    path('meetings/<int:pk>/',               views.meeting_detail,    name='meeting_detail'),
    path('meetings/<int:pk>/edit/',          views.meeting_edit,      name='meeting_edit'),
    path('meetings/<int:pk>/delete/',        views.meeting_delete,    name='meeting_delete'),
    path('meetings/<int:pk>/summarize/',     views.meeting_summarize, name='meeting_summarize'),
    path('calendar/google/connect/',         views.connect_google_calendar,    name='connect_google_calendar'),
    path('calendar/google/callback/',        views.google_calendar_callback,   name='google_calendar_callback'),
    path('calendar/google/disconnect/',      views.disconnect_google_calendar, name='disconnect_google_calendar'),



    #----------------- PROJECT------------------->
    path('projects/',                 views.project_list,   name='project_list'),
    path('projects/create/',          views.project_create, name='project_create'),
    path('projects/<int:pk>/',        views.project_detail, name='project_detail'),
    path('projects/<int:pk>/edit/',   views.project_edit,   name='project_edit'),
    path('projects/<int:pk>/delete/', views.project_delete, name='project_delete'),
    path('projects/<int:pk>/gantt/', views.project_gantt, name='project_gantt'),
    

    #--------------------DOCUMENTS----------------------->
    path('documents/',               views.document_list,    name='document_list'),
    path('documents/upload/',      views.document_upload,  name='document_upload'),
    path('documents/<int:pk>/edit/',      views.document_edit,  name='document_edit'),
    path('documents/<int:pk>/delete/', views.document_delete,  name='document_delete'),
    path('documents/<int:pk>/summarize/', views.document_summarize, name='document_summarize'),


    # --------------------------BILLING----------------------------
    path('billing/',                            views.billing_dashboard,       name='billing_dashboard'),
    path('pricing/',                    views.pricing_page,            name='pricing_page'),
    path('checkout/<str:plan>/',        views.create_checkout_session, name='create_checkout'),
    path('success/',                    views.checkout_success,        name='checkout_success'),
    path('cancel/',                     views.cancel_subscription,     name='cancel_subscription'),
    path('webhook/',                    views.stripe_webhook,          name='stripe_webhook'),

    #----------------------INVITES----------------------
    path('invites/',                        views.invite_list,   name='invite_list'),
    path('send/',                   views.send_invite,   name='send_invite'),
    path('accept/<uuid:token>/',    views.accept_invite, name='accept_invite'),
    path('<int:pk>/revoke/',        views.revoke_invite, name='revoke_invite'),
    
    #----------------------NOTIFICATIONS----------------------
    path('notification/',   views.notification_list,   name='notification_list'),
    path('notification/count/',               views.notification_count,    name='notification_count'),
    path('notification/dropdown/',            views.notification_dropdown, name='notification_dropdown'),
    path('notification/<int:pk>/mark-read/',  views.mark_read,         name='mark_read'),
    path('notification/mark-all-read/',       views.mark_all_read,       name='mark_all_read'),
    path('notification/clear-all/',           views.clear_all,         name='clear_all'),
    path('notifications/preferences/',         views.notification_preferences, name='notification_preferences'),

    #--------------------TIMETRACKING--------------------
    path('timetracking/',          views.timesheet, name='timesheet'),
    path('timetracking/log/',      views.log_time,  name='log_time'),

    #--------------------AUDIT--------------------------
    path('audit/',views.audit_log_list, name='audit_log_list'),
    path('audit/export/',views.export_audit_csv, name='export_audit_csv'),

    #--------------------API----------------------------
    path('', include(router.urls)),

    #--------------------ONBOARDING----------------------
    path('onboarding/', views.onboarding_wizard, name='onboarding_wizard'),
    path('onboarding/step1/', views.onboarding_step1, name='onboarding_step1'),
    path('onboarding/step2/', views.onboarding_step2, name='onboarding_step2'),
    path('onboarding/step3/', views.onboarding_step3, name='onboarding_step3'),
    path('onboarding/step4/', views.onboarding_step4, name='onboarding_step4'),
    path('onboarding/skip/', views.skip_onboarding, name='skip_onboarding'),


    #----------------SLACK------------------------>
    path('slack/',          views.slack_settings_page, name='slack_home'),
    path('slack/settings/', views.slack_settings_page, name='slack_settings_page'),
    path('slack/test/',     views.test_slack,           name='test_slack'),

    #--------------------HIERARCHY & ROLES--------------------
    path('hierarchy/', views.hierarchy_management, name='hierarchy_management'),
    path('hierarchy/assign/', views.assign_role_member, name='assign_role_member'),
    path('hierarchy/member/<int:pk>/edit/', views.edit_role_member, name='edit_role_member'),
    path('hierarchy/member/<int:pk>/toggle-active/', views.toggle_user_active, name='toggle_user_active'),
    path('hierarchy/member/<int:pk>/delete/', views.delete_role_member, name='delete_role_member'),
    path('workforce/', views.workforce_directory, name='workforce_directory'),

    #-----------------------------AI----------------------->

    path('ai/assistant/',      views.assistant,      name='ai_assistant'),
    path('ai/chat/',           views.chat,            name='ai_chat'),
    path('ai/email-writer/',   views.email_writer,    name='ai_email_writer'),
    path('ai/task-generator/', views.task_generator,  name='ai_task_generator'),
    path('ai/summarize/<int:doc_id>/', views.summarize_doc, name='ai_summarize_doc'),
    path('ai/standup/',        views.daily_standup,   name='ai_standup'),
    path('ai/search/',         views.smart_search,    name='ai_search'),
    path('ai/performance-review/<int:employee_id>/', views.performance_review, name='ai_performance_review'),
    path('ai/risk-detector/',  views.risk_detector,   name='ai_risk_detector'),
    path('ai/agenda-builder/', views.agenda_builder,  name='ai_agenda_builder'),
    path('ai/proposal-writer/',views.proposal_writer, name='ai_proposal_writer'),

]
