"""Backoffice des formations (modérateurs) : cours et fichiers, cohortes et inscriptions, participants."""
from .cohorts import (
    cohort_announce, cohort_archive_list, cohort_create, cohort_delete, cohort_detail, cohort_list,
    cohort_restore, cohort_toggle, cohort_update,
)
from .courses import (
    course_create, course_delete, course_detail, course_file_delete, course_file_update, course_list,
    course_update,
)
from .enrollments import ACTION_LABELS, enrollment_action, enrollment_bulk
from .participants import participant_detail, participant_list

__all__ = [
    'ACTION_LABELS', 'cohort_announce', 'cohort_archive_list', 'cohort_create', 'cohort_delete',
    'cohort_detail', 'cohort_list', 'cohort_restore', 'cohort_toggle', 'cohort_update', 'course_create',
    'course_delete', 'course_detail', 'course_file_delete', 'course_file_update', 'course_list',
    'course_update', 'enrollment_action', 'enrollment_bulk', 'participant_detail', 'participant_list',
]
