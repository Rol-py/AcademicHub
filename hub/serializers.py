"""Serializers for the Academic Hub API.

Validation is intentionally explicit where the product has a rule that a plain
model field cannot express, such as ensuring a study session only references
the signed-in user's own subjects.
"""

from __future__ import annotations

from decimal import Decimal

from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from .models import (
    COURSE_COLOURS,
    Course,
    FinanceProfile,
    Goal,
    GoalStatusEvent,
    Idea,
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


def _run_model_validation(instance) -> None:
    """Run model ``full_clean`` and turn any error into a DRF error."""

    try:
        instance.full_clean()
    except DjangoValidationError as exc:
        if hasattr(exc, "message_dict"):
            raise serializers.ValidationError(exc.message_dict) from exc
        raise serializers.ValidationError(exc.messages) from exc


class OwnedCourseField(serializers.PrimaryKeyRelatedField):
    """A course selector limited to the request user's own courses."""

    def get_queryset(self):
        request = self.context.get("request")
        if request is None or not request.user.is_authenticated:
            return Course.objects.none()
        return Course.objects.filter(user=request.user)


class CourseSerializer(serializers.ModelSerializer):
    study_minutes = serializers.SerializerMethodField()
    class_count = serializers.SerializerMethodField()

    class Meta:
        model = Course
        fields = (
            "id",
            "code",
            "name",
            "lecturer",
            "colour",
            "class_count",
            "study_minutes",
            "created_at",
        )
        read_only_fields = ("id", "colour", "class_count", "study_minutes", "created_at")

    def get_class_count(self, obj) -> int:
        return obj.timetable_entries.count()

    def get_study_minutes(self, obj) -> int:
        return sum(session.duration_minutes for session in obj.study_sessions.all())

    def validate_code(self, value: str) -> str:
        code = value.strip().upper()
        request = self.context.get("request")
        queryset = Course.objects.filter(user=request.user, code=code)
        if self.instance is not None:
            queryset = queryset.exclude(pk=self.instance.pk)
        if queryset.exists():
            raise serializers.ValidationError("You already have a course with this code.")
        return code


class TimetableEntrySerializer(serializers.ModelSerializer):
    course = OwnedCourseField()
    course_detail = CourseSerializer(source="course", read_only=True)
    day_label = serializers.CharField(source="get_day_display", read_only=True)
    kind_label = serializers.CharField(source="get_kind_display", read_only=True)
    duration_minutes = serializers.IntegerField(read_only=True)

    class Meta:
        model = TimetableEntry
        fields = (
            "id",
            "course",
            "course_detail",
            "day",
            "day_label",
            "start_time",
            "end_time",
            "venue",
            "kind",
            "kind_label",
            "notes",
            "duration_minutes",
        )

    def validate(self, attrs):
        course = attrs.get("course", getattr(self.instance, "course", None))
        request = self.context["request"]
        if course is not None and course.user_id != request.user.id:
            raise serializers.ValidationError({"course": "Choose one of your own courses."})
        start = attrs.get("start_time", getattr(self.instance, "start_time", None))
        end = attrs.get("end_time", getattr(self.instance, "end_time", None))
        if start and end and end <= start:
            raise serializers.ValidationError(
                {"end_time": "The end time must be after the start time."}
            )
        return attrs


class StudySessionSerializer(serializers.ModelSerializer):
    courses = OwnedCourseField(many=True, required=False)
    course_details = CourseSerializer(source="courses", many=True, read_only=True)
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    duration_minutes = serializers.IntegerField(read_only=True)

    class Meta:
        model = StudySession
        fields = (
            "id",
            "courses",
            "course_details",
            "topics",
            "notes",
            "date",
            "start_time",
            "end_time",
            "status",
            "status_label",
            "duration_minutes",
            "completed_at",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "status", "completed_at", "created_at", "updated_at")

    def validate(self, attrs):
        request = self.context["request"]
        courses = attrs.get("courses")
        if courses is not None:
            for course in courses:
                if course.user_id != request.user.id:
                    raise serializers.ValidationError(
                        {"courses": "Choose only your own subjects."}
                    )
        start = attrs.get("start_time", getattr(self.instance, "start_time", None))
        end = attrs.get("end_time", getattr(self.instance, "end_time", None))
        if start and end and end <= start:
            raise serializers.ValidationError(
                {"end_time": "The end time must be after the start time."}
            )
        topics = attrs.get("topics", getattr(self.instance, "topics", ""))
        if topics is not None and not str(topics).strip():
            raise serializers.ValidationError({"topics": "Enter the topics to study."})
        return attrs

    def create(self, validated_data):
        courses = validated_data.pop("courses", [])
        user = validated_data.pop("user", None) or self.context["request"].user
        session = StudySession.objects.create(user=user, **validated_data)
        session.courses.set(courses)
        return session

    def update(self, instance, validated_data):
        courses = validated_data.pop("courses", None)
        instance = super().update(instance, validated_data)
        if courses is not None:
            instance.courses.set(courses)
        return instance


class StudyMaterialSerializer(serializers.ModelSerializer):
    class Meta:
        model = StudyMaterial
        fields = ("id", "semester", "drive_url", "created_at", "updated_at")
        read_only_fields = ("id", "created_at", "updated_at")

    def validate(self, attrs):
        semester = attrs.get("semester", getattr(self.instance, "semester", ""))
        url = attrs.get("drive_url", getattr(self.instance, "drive_url", ""))
        request = self.context["request"]
        if semester:
            queryset = StudyMaterial.objects.filter(
                user=request.user, semester__iexact=" ".join(semester.split())
            )
            if self.instance is not None:
                queryset = queryset.exclude(pk=self.instance.pk)
            if queryset.exists():
                raise serializers.ValidationError(
                    {"semester": "You already have a card for this semester."}
                )
        host = ""
        if url:
            host = url.split("//", 1)[-1].split("/", 1)[0].lower()
        if host and not (
            host == "drive.google.com"
            or host.endswith(".drive.google.com")
            or host == "docs.google.com"
        ):
            raise serializers.ValidationError(
                {"drive_url": "Paste a Google Drive folder link."}
            )
        return attrs


class WorkoutActivitySerializer(serializers.ModelSerializer):
    kind_label = serializers.CharField(source="get_kind_display", read_only=True)

    class Meta:
        model = WorkoutActivity
        fields = ("id", "day", "kind", "kind_label", "duration_minutes", "notes", "created_at")
        read_only_fields = ("id", "created_at")
        extra_kwargs = {"day": {"write_only": True}}


class WorkoutDaySerializer(serializers.ModelSerializer):
    activities = WorkoutActivitySerializer(many=True, read_only=True)
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    total_minutes = serializers.IntegerField(read_only=True)

    class Meta:
        model = WorkoutDay
        fields = (
            "id",
            "date",
            "status",
            "status_label",
            "notes",
            "activities",
            "total_minutes",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "created_at", "updated_at")

    def validate_date(self, value):
        request = self.context["request"]
        queryset = WorkoutDay.objects.filter(user=request.user, date=value)
        if self.instance is not None:
            queryset = queryset.exclude(pk=self.instance.pk)
        if queryset.exists():
            raise serializers.ValidationError(
                "A workout record already exists for this day."
            )
        return value


class GoalSerializer(serializers.ModelSerializer):
    category_label = serializers.CharField(source="get_category_display", read_only=True)
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    days_remaining = serializers.SerializerMethodField()

    class Meta:
        model = Goal
        fields = (
            "id",
            "title",
            "description",
            "category",
            "category_label",
            "start_date",
            "target_date",
            "desired_outcome",
            "status",
            "status_label",
            "days_remaining",
            "completed_at",
            "created_at",
            "updated_at",
        )
        read_only_fields = (
            "id",
            "status",
            "completed_at",
            "created_at",
            "updated_at",
        )

    def get_days_remaining(self, obj) -> int | None:
        from django.utils import timezone

        if obj.status != "active":
            return None
        return (obj.target_date - timezone.localdate()).days

    def validate(self, attrs):
        start = attrs.get("start_date", getattr(self.instance, "start_date", None))
        target = attrs.get("target_date", getattr(self.instance, "target_date", None))
        if start and target and target < start:
            raise serializers.ValidationError(
                {"target_date": "The target date cannot be before the start date."}
            )
        return attrs


class IdeaSerializer(serializers.ModelSerializer):
    category_label = serializers.CharField(source="get_category_display", read_only=True)
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    converted_goal_title = serializers.CharField(
        source="converted_goal.title", read_only=True, default=None
    )

    class Meta:
        model = Idea
        fields = (
            "id",
            "title",
            "description",
            "category",
            "category_label",
            "status",
            "status_label",
            "converted_goal",
            "converted_goal_title",
            "created_at",
            "updated_at",
        )
        read_only_fields = (
            "id",
            "converted_goal",
            "created_at",
            "updated_at",
        )

    def validate_status(self, value: str) -> str:
        if value == "converted":
            raise serializers.ValidationError(
                "Use the convert action to turn an idea into a goal."
            )
        return value


class TransactionSerializer(serializers.ModelSerializer):
    kind_label = serializers.CharField(source="get_kind_display", read_only=True)
    category_label = serializers.CharField(source="get_category_display", read_only=True)

    class Meta:
        model = Transaction
        fields = (
            "id",
            "kind",
            "kind_label",
            "description",
            "category",
            "category_label",
            "amount",
            "date",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "created_at", "updated_at")

    def validate_amount(self, value: Decimal) -> Decimal:
        if value is None or value <= 0:
            raise serializers.ValidationError("Enter an amount greater than zero.")
        return value


class FinanceProfileSerializer(serializers.ModelSerializer):
    class Meta:
        model = FinanceProfile
        fields = ("opening_balance", "updated_at")
        read_only_fields = ("updated_at",)


class TaskSerializer(serializers.ModelSerializer):
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    is_overdue = serializers.SerializerMethodField()
    is_due_today = serializers.SerializerMethodField()

    class Meta:
        model = Task
        fields = (
            "id",
            "title",
            "due_date",
            "status",
            "status_label",
            "is_overdue",
            "is_due_today",
            "completed_at",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "completed_at", "created_at", "updated_at")

    def get_is_overdue(self, obj) -> bool:
        from django.utils import timezone

        return bool(
            obj.status == "open" and obj.due_date and obj.due_date < timezone.localdate()
        )

    def get_is_due_today(self, obj) -> bool:
        from django.utils import timezone

        return bool(
            obj.status == "open" and obj.due_date == timezone.localdate()
        )


class UserSettingsSerializer(serializers.ModelSerializer):
    class Meta:
        model = UserSettings
        fields = (
            "theme",
            "accent",
            "notifications_enabled",
            "study_notifications",
            "lecture_notifications",
            "task_notifications",
            "workout_notifications",
            "workout_reminder_time",
            "install_prompt_dismissed",
            "updated_at",
        )
        read_only_fields = ("updated_at",)


class PushSubscriptionSerializer(serializers.ModelSerializer):
    class Meta:
        model = PushSubscription
        fields = ("endpoint", "p256dh", "auth", "user_agent", "is_active", "last_seen_at")
        read_only_fields = ("is_active", "last_seen_at")


class GoalStatusEventSerializer(serializers.ModelSerializer):
    class Meta:
        model = GoalStatusEvent
        fields = ("from_status", "to_status", "occurred_at")
