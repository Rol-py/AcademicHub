"""REST API views for Academic Hub."""

from __future__ import annotations

import calendar
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal

from django.conf import settings
from django.contrib.auth import authenticate, get_user_model
from django.db import transaction as db_transaction
from django.db.models import Sum
from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.authtoken.models import Token
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import (
    Course,
    FinanceProfile,
    Goal,
    GoalStatusEvent,
    Idea,
    NotificationLog,
    PushSubscription,
    StudyMaterial,
    StudySession,
    Task,
    TimetableEntry,
    Transaction,
    UserSettings,
    WorkoutActivity,
    WorkoutDay,
)
from .push import vapid_configured, vapid_public_key
from .scheduling import active_device_count, dispatch_due_notifications, send_test_notification
from .serializers import (
    CourseSerializer,
    FinanceProfileSerializer,
    GoalSerializer,
    IdeaSerializer,
    StudyMaterialSerializer,
    StudySessionSerializer,
    TaskSerializer,
    TimetableEntrySerializer,
    TransactionSerializer,
    UserSettingsSerializer,
    WorkoutActivitySerializer,
    WorkoutDaySerializer,
)

User = get_user_model()


# ---------------------------------------------------------------------------
# Authentication
# ---------------------------------------------------------------------------


def _display_name(user) -> str:
    return (user.get_full_name() or "").strip() or user.first_name or user.username


def _user_payload(user) -> dict:
    settings_obj = UserSettings.for_user(user)
    return {
        "user": {
            "id": user.pk,
            "username": user.username,
            "first_name": user.first_name,
            "display_name": _display_name(user),
        },
        "settings": UserSettingsSerializer(settings_obj).data,
        "push_devices": active_device_count(user),
        "push_configured": vapid_configured(),
    }


class LoginView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        username = str(request.data.get("username", "")).strip()
        password = request.data.get("password", "")
        if not username or not password:
            return Response(
                {"detail": "Enter your username and password."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        user = authenticate(request, username=username, password=password)
        if user is None or not user.is_active:
            return Response(
                {"detail": "The username or password is not correct."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        token, _ = Token.objects.get_or_create(user=user)
        return Response({**_user_payload(user), "token": token.key})


class RegisterView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        if not getattr(settings, "ALLOW_REGISTRATION", True):
            return Response(
                {"detail": "Account creation is disabled on this server."},
                status=status.HTTP_403_FORBIDDEN,
            )
        username = str(request.data.get("username", "")).strip()
        password = request.data.get("password", "")
        first_name = str(request.data.get("first_name", "")).strip()
        if len(username) < 3:
            return Response(
                {"username": "Use at least 3 characters."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if User.objects.filter(username__iexact=username).exists():
            return Response(
                {"username": "That username is already taken."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if len(password) < 8:
            return Response(
                {"password": "Use a password of at least 8 characters."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        with db_transaction.atomic():
            user = User.objects.create_user(
                username=username, password=password, first_name=first_name[:150]
            )
            UserSettings.for_user(user)
            token = Token.objects.create(user=user)
        return Response(
            {**_user_payload(user), "token": token.key},
            status=status.HTTP_201_CREATED,
        )


class MeView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(_user_payload(request.user))


class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        Token.objects.filter(user=request.user).delete()
        return Response({"detail": "Signed out."})


# ---------------------------------------------------------------------------
# Shared viewset helpers
# ---------------------------------------------------------------------------


class OwnedViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return super().get_queryset().filter(user=self.request.user)

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)


# ---------------------------------------------------------------------------
# Academics
# ---------------------------------------------------------------------------


class CourseViewSet(OwnedViewSet):
    serializer_class = CourseSerializer
    queryset = Course.objects.all()

    def get_queryset(self):
        queryset = super().get_queryset()
        search = self.request.query_params.get("q", "").strip()
        if search:
            from django.db.models import Q

            queryset = queryset.filter(
                Q(code__icontains=search) | Q(name__icontains=search)
            )
        return queryset


class TimetableEntryViewSet(OwnedViewSet):
    serializer_class = TimetableEntrySerializer
    queryset = TimetableEntry.objects.select_related("course")

    def get_queryset(self):
        queryset = super().get_queryset()
        day = self.request.query_params.get("day")
        course = self.request.query_params.get("course")
        if day not in (None, ""):
            queryset = queryset.filter(day=day)
        if course not in (None, ""):
            queryset = queryset.filter(course_id=course)
        return queryset


class StudySessionViewSet(OwnedViewSet):
    serializer_class = StudySessionSerializer
    queryset = StudySession.objects.prefetch_related("courses")

    def get_queryset(self):
        queryset = super().get_queryset()
        status_filter = self.request.query_params.get("status")
        date_from = self.request.query_params.get("from")
        date_to = self.request.query_params.get("to")
        history = self.request.query_params.get("history")
        if status_filter:
            queryset = queryset.filter(status=status_filter)
        if date_from:
            queryset = queryset.filter(date__gte=date_from)
        if date_to:
            queryset = queryset.filter(date__lte=date_to)
        if history == "1":
            queryset = queryset.filter(status__in=("completed", "missed"))
        elif history == "0":
            queryset = queryset.filter(status="planned")
        return queryset

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)

    @action(detail=True, methods=["post"])
    def complete(self, request, pk=None):
        session = self.get_object()
        session.status = "completed"
        session.completed_at = timezone.now()
        session.save()
        return Response(self.get_serializer(session).data)

    @action(detail=True, methods=["post"])
    def miss(self, request, pk=None):
        session = self.get_object()
        session.status = "missed"
        session.completed_at = None
        session.save()
        return Response(self.get_serializer(session).data)

    @action(detail=True, methods=["post"])
    def reopen(self, request, pk=None):
        session = self.get_object()
        session.status = "planned"
        session.completed_at = None
        session.save()
        return Response(self.get_serializer(session).data)


class StudyMaterialViewSet(OwnedViewSet):
    serializer_class = StudyMaterialSerializer
    queryset = StudyMaterial.objects.all()


# ---------------------------------------------------------------------------
# Workout
# ---------------------------------------------------------------------------


class WorkoutDayViewSet(OwnedViewSet):
    serializer_class = WorkoutDaySerializer
    queryset = WorkoutDay.objects.prefetch_related("activities")

    def get_queryset(self):
        queryset = super().get_queryset()
        year = self.request.query_params.get("year")
        month = self.request.query_params.get("month")
        date_from = self.request.query_params.get("from")
        date_to = self.request.query_params.get("to")
        if year and month:
            queryset = queryset.filter(date__year=int(year), date__month=int(month))
        if date_from:
            queryset = queryset.filter(date__gte=date_from)
        if date_to:
            queryset = queryset.filter(date__lte=date_to)
        return queryset

    def create(self, request, *args, **kwargs):
        # A day is unique per user. An accidental second save from the client
        # updates the existing record instead of destroying its activities.
        raw_date = request.data.get("date")
        existing = None
        if raw_date:
            existing = WorkoutDay.objects.filter(
                user=request.user, date=raw_date
            ).first()
        if existing is not None:
            serializer = self.get_serializer(existing, data=request.data, partial=True)
            serializer.is_valid(raise_exception=True)
            serializer.save()
            return Response(serializer.data, status=status.HTTP_200_OK)
        return super().create(request, *args, **kwargs)


class WorkoutActivityViewSet(viewsets.ModelViewSet):
    serializer_class = WorkoutActivitySerializer
    permission_classes = [IsAuthenticated]
    queryset = WorkoutActivity.objects.select_related("day")

    def get_queryset(self):
        queryset = self.queryset.filter(day__user=self.request.user)
        day = self.request.query_params.get("day")
        date_param = self.request.query_params.get("date")
        if day:
            queryset = queryset.filter(day_id=day)
        if date_param:
            queryset = queryset.filter(day__date=date_param)
        return queryset

    def perform_create(self, serializer):
        day = serializer.validated_data.get("day")
        if day is None or day.user_id != self.request.user.id:
            from rest_framework.exceptions import ValidationError

            raise ValidationError({"day": "Choose one of your own workout days."})
        activity = serializer.save()
        if day.status != "completed":
            day.status = "completed"
            day.save(update_fields=["status", "updated_at"])
        return activity


# ---------------------------------------------------------------------------
# Goals and ideas
# ---------------------------------------------------------------------------


class GoalViewSet(OwnedViewSet):
    serializer_class = GoalSerializer
    queryset = Goal.objects.prefetch_related("status_events")

    def get_queryset(self):
        queryset = super().get_queryset()
        goal_status = self.request.query_params.get("status")
        category = self.request.query_params.get("category")
        if goal_status:
            queryset = queryset.filter(status=goal_status)
        if category:
            queryset = queryset.filter(category=category)
        return queryset

    def perform_create(self, serializer):
        goal = serializer.save(user=self.request.user)
        GoalStatusEvent.objects.create(goal=goal, from_status="", to_status="active")
        return goal

    @action(detail=True, methods=["post"])
    def complete(self, request, pk=None):
        goal = self.get_object()
        if goal.status != "completed":
            goal.status = "completed"
            goal.completed_at = timezone.now()
            goal.save()
            GoalStatusEvent.objects.create(
                goal=goal, from_status="active", to_status="completed"
            )
        return Response(self.get_serializer(goal).data)

    @action(detail=True, methods=["post"])
    def reopen(self, request, pk=None):
        goal = self.get_object()
        if goal.status == "completed":
            goal.status = "active"
            goal.completed_at = None
            goal.save()
            GoalStatusEvent.objects.create(
                goal=goal, from_status="completed", to_status="active"
            )
        return Response(self.get_serializer(goal).data)


class IdeaViewSet(OwnedViewSet):
    serializer_class = IdeaSerializer
    queryset = Idea.objects.select_related("converted_goal")

    def get_queryset(self):
        queryset = super().get_queryset()
        idea_status = self.request.query_params.get("status")
        if idea_status:
            queryset = queryset.filter(status=idea_status)
        return queryset

    @action(detail=True, methods=["post"])
    def convert(self, request, pk=None):
        idea = self.get_object()
        if idea.converted_goal_id:
            return Response(
                {"detail": "This idea has already become a goal."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        today = timezone.localdate()
        payload = {
            "title": str(request.data.get("title") or idea.title).strip()[:180],
            "description": str(request.data.get("description") or idea.description),
            "category": request.data.get("category") or idea.category,
            "start_date": request.data.get("start_date") or today.isoformat(),
            "target_date": request.data.get("target_date")
            or (today + timedelta(days=30)).isoformat(),
            "desired_outcome": str(
                request.data.get("desired_outcome") or idea.description
            ),
        }
        serializer = GoalSerializer(
            data=payload, context=self.get_serializer_context()
        )
        serializer.is_valid(raise_exception=True)
        goal = serializer.save(user=request.user)
        GoalStatusEvent.objects.create(goal=goal, from_status="", to_status="active")
        idea.status = "converted"
        idea.converted_goal = goal
        idea.save()
        return Response(
            {
                "idea": self.get_serializer(idea).data,
                "goal": GoalSerializer(goal, context=self.get_serializer_context()).data,
            }
        )


# ---------------------------------------------------------------------------
# Money
# ---------------------------------------------------------------------------


def _finance_profile(user) -> FinanceProfile:
    profile, _ = FinanceProfile.objects.get_or_create(user=user)
    return profile


class MoneyProfileView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(FinanceProfileSerializer(_finance_profile(request.user)).data)

    def patch(self, request):
        profile = _finance_profile(request.user)
        serializer = FinanceProfileSerializer(profile, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)


class TransactionViewSet(OwnedViewSet):
    serializer_class = TransactionSerializer
    queryset = Transaction.objects.all()

    def get_queryset(self):
        queryset = super().get_queryset()
        kind = self.request.query_params.get("kind")
        category = self.request.query_params.get("category")
        year = self.request.query_params.get("year")
        month = self.request.query_params.get("month")
        if kind:
            queryset = queryset.filter(kind=kind)
        if category:
            queryset = queryset.filter(category=category)
        if year and month:
            queryset = queryset.filter(date__year=int(year), date__month=int(month))
        return queryset


class TaskViewSet(OwnedViewSet):
    serializer_class = TaskSerializer
    queryset = Task.objects.all()

    def get_queryset(self):
        queryset = super().get_queryset()
        task_status = self.request.query_params.get("status")
        if task_status:
            queryset = queryset.filter(status=task_status)
        return queryset

    @action(detail=True, methods=["post"])
    def complete(self, request, pk=None):
        task = self.get_object()
        task.status = "done"
        task.completed_at = timezone.now()
        task.save()
        return Response(self.get_serializer(task).data)

    @action(detail=True, methods=["post"])
    def reopen(self, request, pk=None):
        task = self.get_object()
        task.status = "open"
        task.completed_at = None
        task.save()
        return Response(self.get_serializer(task).data)


# ---------------------------------------------------------------------------
# Settings and overview helpers
# ---------------------------------------------------------------------------


class SettingsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(UserSettingsSerializer(UserSettings.for_user(request.user)).data)

    def patch(self, request):
        settings_obj = UserSettings.for_user(request.user)
        serializer = UserSettingsSerializer(settings_obj, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)


def _month_bounds(day: date) -> tuple[date, date]:
    start = day.replace(day=1)
    end = day.replace(day=calendar.monthrange(day.year, day.month)[1])
    return start, end


def _shift_month(day: date, delta: int) -> date:
    month_index = day.year * 12 + (day.month - 1) + delta
    year, month = divmod(month_index, 12)
    return date(year, month + 1, 1)


def _last_months(today: date, count: int) -> list[date]:
    return [_shift_month(today.replace(day=1), -i) for i in range(count - 1, -1, -1)]


def _next_class(user, now) -> dict | None:
    today = now.date()
    for offset in range(0, 15):
        day = today + timedelta(days=offset)
        entries = (
            TimetableEntry.objects.filter(user=user, day=day.weekday())
            .select_related("course")
            .order_by("start_time")
        )
        for entry in entries:
            if offset == 0 and entry.start_time <= now.time():
                continue
            return {
                "id": entry.pk,
                "course": entry.course.code,
                "course_name": entry.course.name,
                "colour": entry.course.colour,
                "kind": entry.kind,
                "kind_label": entry.get_kind_display(),
                "venue": entry.venue,
                "start_time": entry.start_time.strftime("%H:%M"),
                "end_time": entry.end_time.strftime("%H:%M"),
                "occurs_on": day.isoformat(),
                "day_label": day.strftime("%A"),
            }
    return None


def _workout_streak(user, today: date) -> int:
    completed = set(
        WorkoutDay.objects.filter(
            user=user,
            date__gte=today - timedelta(days=365),
            date__lte=today,
            status="completed",
        ).values_list("date", flat=True)
    )
    cursor = today
    if cursor not in completed:
        cursor -= timedelta(days=1)
    streak = 0
    while cursor in completed and streak < 365:
        streak += 1
        cursor -= timedelta(days=1)
    return streak


def _recent_activity(user) -> list[dict]:
    rows: list[dict] = []

    for session in (
        StudySession.objects.filter(user=user, status="completed", completed_at__isnull=False)
        .prefetch_related("courses")
        .order_by("-completed_at")[:6]
    ):
        subjects = ", ".join(course.code for course in session.courses.all())
        rows.append(
            {
                "kind": "academic",
                "title": "Study session completed",
                "detail": f"{session.topics}" + (f" · {subjects}" if subjects else ""),
                "at": session.completed_at.isoformat(),
            }
        )

    for goal in Goal.objects.filter(user=user, status="completed", completed_at__isnull=False).order_by("-completed_at")[:6]:
        rows.append(
            {
                "kind": "goal",
                "title": "Goal completed",
                "detail": goal.title,
                "at": goal.completed_at.isoformat(),
            }
        )

    for day in WorkoutDay.objects.filter(user=user).prefetch_related("activities").order_by("-updated_at")[:6]:
        activities = list(day.activities.all())
        detail = f"{day.total_minutes} min"
        if activities:
            detail = f"{', '.join(a.get_kind_display() for a in activities[:2])} · {detail}"
        rows.append(
            {
                "kind": "workout",
                "title": "Workout day updated",
                "detail": detail,
                "at": day.updated_at.isoformat(),
            }
        )

    for item in Transaction.objects.filter(user=user).order_by("-created_at")[:6]:
        rows.append(
            {
                "kind": "money",
                "title": "Income recorded" if item.kind == "income" else "Expense recorded",
                "detail": f"{item.description} · TSh {item.amount:,.2f}",
                "at": item.created_at.isoformat(),
            }
        )

    for idea in Idea.objects.filter(user=user).order_by("-created_at")[:4]:
        rows.append(
            {
                "kind": "idea",
                "title": "Idea captured",
                "detail": idea.title,
                "at": idea.created_at.isoformat(),
            }
        )

    for task in Task.objects.filter(user=user, status="done", completed_at__isnull=False).order_by("-completed_at")[:4]:
        rows.append(
            {
                "kind": "task",
                "title": "Task completed",
                "detail": task.title,
                "at": task.completed_at.isoformat(),
            }
        )

    rows.sort(key=lambda row: row["at"], reverse=True)
    return rows[:8]


class OverviewView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        user = request.user
        now = timezone.localtime()
        today = now.date()
        week_start = today - timedelta(days=today.weekday())
        week_end = week_start + timedelta(days=6)

        # Academics -------------------------------------------------------
        weekly_sessions = list(
            StudySession.objects.filter(
                user=user, date__gte=week_start, date__lte=week_end
            ).prefetch_related("courses")
        )
        completed_week = [s for s in weekly_sessions if s.status == "completed"]
        considered = [s for s in weekly_sessions if s.status in ("completed", "missed")]
        academic_rate = (
            round(len(completed_week) / len(considered) * 100) if considered else 0
        )
        study_minutes = sum(s.duration_minutes for s in completed_week)
        upcoming_study = StudySession.objects.filter(
            user=user, status="planned", date__gte=today
        ).count()

        graph_start = today - timedelta(days=6)
        graph_sessions = list(
            StudySession.objects.filter(
                user=user,
                status="completed",
                date__gte=graph_start,
                date__lte=today,
            )
        )
        academic_graph = []
        for offset in range(6, -1, -1):
            day = today - timedelta(days=offset)
            minutes = sum(
                s.duration_minutes for s in graph_sessions if s.date == day
            )
            academic_graph.append({"label": day.strftime("%a"), "value": minutes})

        # Workout ---------------------------------------------------------
        month_start, month_end = _month_bounds(today)
        month_days = list(
            WorkoutDay.objects.filter(
                user=user, date__gte=month_start, date__lte=month_end
            ).prefetch_related("activities")
        )
        completed_days = [d for d in month_days if d.status == "completed"]
        missed_days = [d for d in month_days if d.status == "missed"]
        elapsed_days = min(today.day, month_end.day)
        workout_rate = (
            round(len(completed_days) / elapsed_days * 100) if elapsed_days else 0
        )
        workout_minutes = sum(d.total_minutes for d in completed_days)
        streak = _workout_streak(user, today)

        workout_graph = []
        for offset in range(7, -1, -1):
            week_anchor = today - timedelta(days=offset * 7)
            start = week_anchor - timedelta(days=week_anchor.weekday())
            end = start + timedelta(days=6)
            count = WorkoutDay.objects.filter(
                user=user, status="completed", date__gte=start, date__lte=end
            ).count()
            workout_graph.append(
                {"label": start.strftime("%d %b"), "value": count}
            )

        # Goals -----------------------------------------------------------
        goals_total = Goal.objects.filter(user=user).count()
        goals_completed = Goal.objects.filter(user=user, status="completed").count()
        goals_active = Goal.objects.filter(user=user, status="active").count()
        goal_rate = round(goals_completed / goals_total * 100) if goals_total else 0

        goal_graph = []
        for month in _last_months(today, 6):
            next_month = _shift_month(month, 1)
            count = GoalStatusEvent.objects.filter(
                goal__user=user,
                to_status="completed",
                occurred_at__date__gte=month,
                occurred_at__date__lt=next_month,
            ).count()
            goal_graph.append({"label": month.strftime("%b"), "value": count})

        # Money -----------------------------------------------------------
        profile = _finance_profile(user)
        income = (
            Transaction.objects.filter(user=user, kind="income").aggregate(
                total=Sum("amount")
            )["total"]
            or Decimal("0")
        )
        expenses = (
            Transaction.objects.filter(user=user, kind="expense").aggregate(
                total=Sum("amount")
            )["total"]
            or Decimal("0")
        )
        balance = profile.opening_balance + income - expenses

        money_graph = []
        for month in _last_months(today, 6):
            next_month = _shift_month(month, 1)
            month_income = (
                Transaction.objects.filter(
                    user=user,
                    kind="income",
                    date__gte=month,
                    date__lt=next_month,
                ).aggregate(total=Sum("amount"))["total"]
                or Decimal("0")
            )
            month_expenses = (
                Transaction.objects.filter(
                    user=user,
                    kind="expense",
                    date__gte=month,
                    date__lt=next_month,
                ).aggregate(total=Sum("amount"))["total"]
                or Decimal("0")
            )
            money_graph.append(
                {
                    "label": month.strftime("%b"),
                    "income": float(month_income),
                    "expenses": float(month_expenses),
                }
            )

        # Tasks -----------------------------------------------------------
        open_tasks = Task.objects.filter(user=user, status="open").order_by(
            "due_date", "-created_at"
        )
        task_items = TaskSerializer(
            open_tasks[:8], many=True, context={"request": request}
        ).data

        return Response(
            {
                "today": today.isoformat(),
                "academics": {
                    "courses": Course.objects.filter(user=user).count(),
                    "weekly_classes": TimetableEntry.objects.filter(user=user).count(),
                    "completion_rate": academic_rate,
                    "completed_sessions": len(completed_week),
                    "total_sessions": len(weekly_sessions),
                    "study_minutes": study_minutes,
                    "upcoming_sessions": upcoming_study,
                    "next_class": _next_class(user, now),
                },
                "workout": {
                    "completed_days": len(completed_days),
                    "missed_days": len(missed_days),
                    "elapsed_days": elapsed_days,
                    "consistency": workout_rate,
                    "minutes": workout_minutes,
                    "streak": streak,
                },
                "goals": {
                    "active": goals_active,
                    "completed": goals_completed,
                    "total": goals_total,
                    "completion_rate": goal_rate,
                },
                "money": {
                    "opening_balance": float(profile.opening_balance),
                    "income": float(income),
                    "expenses": float(expenses),
                    "balance": float(balance),
                    "currency": "TSh",
                },
                "tasks": {
                    "open_count": open_tasks.count(),
                    "items": task_items,
                },
                "recent": _recent_activity(user),
                "graphs": {
                    "academics": {
                        "labels": [row["label"] for row in academic_graph],
                        "series": [
                            {
                                "name": "Study minutes completed",
                                "data": [row["value"] for row in academic_graph],
                            }
                        ],
                    },
                    "workout": {
                        "labels": [row["label"] for row in workout_graph],
                        "series": [
                            {
                                "name": "Completed workout days",
                                "data": [row["value"] for row in workout_graph],
                            }
                        ],
                    },
                    "goals": {
                        "labels": [row["label"] for row in goal_graph],
                        "series": [
                            {
                                "name": "Goals completed",
                                "data": [row["value"] for row in goal_graph],
                            }
                        ],
                    },
                    "money": {
                        "labels": [row["label"] for row in money_graph],
                        "series": [
                            {
                                "name": "Income",
                                "data": [row["income"] for row in money_graph],
                            },
                            {
                                "name": "Expenses",
                                "data": [row["expenses"] for row in money_graph],
                            },
                        ],
                    },
                },
            }
        )


class MoneySummaryView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        user = request.user
        today = timezone.localdate()
        profile = _finance_profile(user)
        transactions = list(Transaction.objects.filter(user=user))
        income = sum(
            (t.amount for t in transactions if t.kind == "income"), Decimal("0")
        )
        expenses = sum(
            (t.amount for t in transactions if t.kind == "expense"), Decimal("0")
        )
        balance = profile.opening_balance + income - expenses

        category_totals: dict[tuple[str, str], Decimal] = defaultdict(lambda: Decimal("0"))
        for item in transactions:
            category_totals[(item.kind, item.category)] += item.amount

        # Build readable labels from the model choices.
        from .models import TRANSACTION_CATEGORY_CHOICES

        category_labels = dict(TRANSACTION_CATEGORY_CHOICES)
        categories = []
        for (kind, category), total in sorted(
            category_totals.items(), key=lambda row: row[1], reverse=True
        ):
            base = income if kind == "income" else expenses
            categories.append(
                {
                    "kind": kind,
                    "category": category,
                    "label": category_labels.get(category, category.title()),
                    "total": float(total),
                    "share": round(float(total / base * 100), 1) if base else 0,
                }
            )

        monthly = []
        for month in _last_months(today, 6):
            next_month = _shift_month(month, 1)
            monthly.append(
                {
                    "label": month.strftime("%b %Y"),
                    "income": float(
                        sum(
                            (
                                t.amount
                                for t in transactions
                                if t.kind == "income"
                                and month <= t.date < next_month
                            ),
                            Decimal("0"),
                        )
                    ),
                    "expenses": float(
                        sum(
                            (
                                t.amount
                                for t in transactions
                                if t.kind == "expense"
                                and month <= t.date < next_month
                            ),
                            Decimal("0"),
                        )
                    ),
                }
            )

        return Response(
            {
                "opening_balance": float(profile.opening_balance),
                "income": float(income),
                "expenses": float(expenses),
                "balance": float(balance),
                "currency": "TSh",
                "category_breakdown": categories,
                "monthly": monthly,
            }
        )


# ---------------------------------------------------------------------------
# Notifications
# ---------------------------------------------------------------------------


class NotificationConfigView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        settings_obj = UserSettings.for_user(request.user)
        return Response(
            {
                "vapid_public_key": vapid_public_key(),
                "push_configured": vapid_configured(),
                "devices": active_device_count(request.user),
                "settings": UserSettingsSerializer(settings_obj).data,
            }
        )


class PushSubscribeView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        endpoint = request.data.get("endpoint")
        keys = request.data.get("keys") or {}
        p256dh = keys.get("p256dh")
        auth = keys.get("auth")
        if not endpoint or not p256dh or not auth:
            return Response(
                {"detail": "The push subscription is incomplete."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        user_agent = request.META.get("HTTP_USER_AGENT", "")[:300]
        subscription, _ = PushSubscription.objects.update_or_create(
            endpoint=endpoint,
            defaults={
                "user": request.user,
                "p256dh": p256dh,
                "auth": auth,
                "user_agent": user_agent,
                "is_active": True,
                "last_seen_at": timezone.now(),
            },
        )
        return Response(
            {
                "detail": "This device will receive system notifications.",
                "devices": active_device_count(request.user),
                "id": subscription.pk,
            }
        )


class PushUnsubscribeView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        endpoint = request.data.get("endpoint")
        if endpoint:
            PushSubscription.objects.filter(
                user=request.user, endpoint=endpoint
            ).delete()
        return Response({"devices": active_device_count(request.user)})


class NotificationTestView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        result = send_test_notification(request.user)
        if result.sent:
            return Response({"detail": "Test notification sent.", "sent": True})
        if result.reason == "no-device":
            return Response(
                {"detail": "No device is subscribed yet.", "sent": False},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if result.reason == "push-not-configured":
            return Response(
                {"detail": "Push is not configured on the server.", "sent": False},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        return Response(
            {"detail": "The notification could not be delivered.", "sent": False},
            status=status.HTTP_502_BAD_GATEWAY,
        )


class ScheduleCheckView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        results = dispatch_due_notifications(request.user)
        return Response(
            {
                "checked": True,
                "sent": sum(1 for item in results if item.sent),
                "candidates": len(results),
            }
        )


class NotificationStatusView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        logs = NotificationLog.objects.filter(user=request.user)[:10]
        return Response(
            {
                "devices": active_device_count(request.user),
                "recent_delivery_count": logs.count(),
                "last_delivery": (
                    {
                        "title": logs[0].title,
                        "status": logs[0].status,
                        "at": logs[0].created_at.isoformat(),
                    }
                    if logs
                    else None
                ),
            }
        )
