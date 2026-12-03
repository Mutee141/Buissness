import logging
from datetime import datetime
from django.conf import settings
from django.utils import timezone
import google.oauth2.credentials
import google.auth.transport.requests
from googleapiclient.discovery import build
from .models import GoogleCalendarToken

logger = logging.getLogger(__name__)

def get_google_calendar_client(user):
    """
    Gets or refreshes Google Calendar credentials for a user,
    returning a built calendar service instance.
    """
    try:
        token = GoogleCalendarToken.objects.get(user=user)
    except GoogleCalendarToken.DoesNotExist:
        return None

    creds = google.oauth2.credentials.Credentials(
        token=token.access_token,
        refresh_token=token.refresh_token,
        token_uri=token.token_uri,
        client_id=token.client_id,
        client_secret=token.client_secret,
        scopes=token.scopes.split(',')
    )

    # Refresh token if expired or close to expiring
    if creds.expired or (token.expires_at and (token.expires_at - timezone.now()).total_seconds() < 60):
        try:
            request = google.auth.transport.requests.Request()
            creds.refresh(request)
            
            token.access_token = creds.token
            if creds.expiry:
                expiry = creds.expiry
                token.expires_at = timezone.make_aware(expiry) if timezone.is_naive(expiry) else expiry
            token.save()
        except Exception as e:
            logger.error(f"Failed to refresh Google Calendar token for user {user.email}: {e}")
            return None

    try:
        service = build('calendar', 'v3', credentials=creds)
        return service
    except Exception as e:
        logger.error(f"Failed to build Google Calendar service for user {user.email}: {e}")
        return None

def sync_meeting_to_google(meeting):
    """
    Syncs a Meeting instance to Google Calendar:
    - Creates a new event or updates an existing one.
    - Sets summary, description, start/end datetimes, location.
    - Invites attendees (sending email updates).
    - Requests generation of a Google Meet link.
    """
    service = get_google_calendar_client(meeting.organizer)
    if not service:
        meeting.sync_status = 'failed'
        meeting.save(update_fields=['sync_status'])
        return False

    # Build attendees list using their email addresses
    attendees_list = []
    for attendee in meeting.attendees.all():
        if attendee.email:
            attendees_list.append({'email': attendee.email})

    # Prepare event payload
    event_body = {
        'summary': meeting.title,
        'description': meeting.description or '',
        'start': {
            'dateTime': meeting.start_time.isoformat(),
            'timeZone': settings.TIME_ZONE,
        },
        'end': {
            'dateTime': meeting.end_time.isoformat(),
            'timeZone': settings.TIME_ZONE,
        },
        'attendees': attendees_list,
        'location': meeting.location or '',
    }

    # If new event, request Google Meet creation
    if not meeting.google_event_id:
        event_body['conferenceData'] = {
            'createRequest': {
                'requestId': f"meeting-{meeting.id}-{int(timezone.now().timestamp())}",
                'conferenceSolutionKey': {'type': 'hangoutsMeeting'}
            }
        }

    try:
        if meeting.google_event_id:
            # Update existing event
            event = service.events().patch(
                calendarId='primary',
                eventId=meeting.google_event_id,
                body=event_body,
                sendUpdates='all',
                conferenceDataVersion=1
            ).execute()
        else:
            # Insert new event
            event = service.events().insert(
                calendarId='primary',
                body=event_body,
                sendUpdates='all',
                conferenceDataVersion=1
            ).execute()

        # Update meeting model fields with integration details
        meeting.google_event_id = event.get('id')
        
        meet_link = None
        conf_data = event.get('conferenceData', {})
        if conf_data:
            entry_points = conf_data.get('entryPoints', [])
            for ep in entry_points:
                if ep.get('entryPointType') == 'video':
                    meet_link = ep.get('uri')
                    break
        
        if meet_link:
            meeting.google_meet_link = meet_link
            meeting.meeting_link = meet_link  # Set main link to Google Meet link
            
        meeting.sync_status = 'synced'
        meeting.last_synced = timezone.now()
        meeting.save(update_fields=['google_event_id', 'google_meet_link', 'meeting_link', 'sync_status', 'last_synced'])
        return True

    except Exception as e:
        logger.error(f"Failed to sync meeting {meeting.id} to Google Calendar: {e}")
        meeting.sync_status = 'failed'
        meeting.save(update_fields=['sync_status'])
        return False

def delete_meeting_from_google(meeting):
    """
    Deletes the Google Calendar event when a meeting is deleted in NexaOps.
    """
    if not meeting.google_event_id:
        return True

    service = get_google_calendar_client(meeting.organizer)
    if not service:
        return False

    try:
        service.events().delete(
            calendarId='primary',
            eventId=meeting.google_event_id,
            sendUpdates='all'
        ).execute()
        return True
    except Exception as e:
        logger.error(f"Failed to delete meeting {meeting.id} from Google Calendar: {e}")
        return False
