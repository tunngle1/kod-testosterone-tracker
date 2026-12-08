"""Константы трекера «Код тестостерона»."""

# Показатели матрицы состояния (шкала 1–10)
STATE_METRICS = [
    "sleep",
    "energy",
    "libido",
    "morning_erection",
    "recovery",
    "motivation",
    "concentration",
    "mood",
    "stress",
    "daytime_wellbeing",
    "strength",
    "fitness",
    "belly_weight",
    "workout_quality",
]

STATE_METRICS_LABELS = {
    "sleep": "Сон",
    "energy": "Энергия",
    "libido": "Либидо",
    "morning_erection": "Утренняя эрекция",
    "recovery": "Восстановление",
    "motivation": "Мотивация",
    "concentration": "Концентрация",
    "mood": "Настроение",
    "stress": "Стресс",
    "daytime_wellbeing": "Самочувствие днём",
    "strength": "Силовые",
    "fitness": "Форма",
    "belly_weight": "Живот / вес",
    "workout_quality": "Качество тренировок",
}

# Ключевые показатели для точки А и недельного check-in
CORE_METRICS = [
    "sleep",
    "energy",
    "libido",
    "morning_erection",
    "recovery",
    "stress",
]

CORE_METRICS_LABELS = {k: STATE_METRICS_LABELS[k] for k in CORE_METRICS}

# Факторы разрушения состояния
DESTRUCTION_FACTORS = [
    "snoring",
    "daytime_sleepiness",
    "sweet_cravings",
    "alcohol",
    "work_overload",
    "sleep_deprivation",
    "stress",
    "training_without_recovery",
    "hard_calorie_deficit",
    "excess_weight",
    "supplements_without_reason",
]

DESTRUCTION_FACTOR_LABELS = {
    "snoring": "Храп",
    "daytime_sleepiness": "Дневная сонливость",
    "sweet_cravings": "Тяга к сладкому / калорийному",
    "alcohol": "Алкоголь",
    "work_overload": "Перегруз по работе",
    "sleep_deprivation": "Недосып",
    "stress": "Стресс",
    "training_without_recovery": "Тренировки без восстановления",
    "hard_calorie_deficit": "Жёсткий дефицит питания",
    "excess_weight": "Лишний вес / живот",
    "supplements_without_reason": "БАДы без понимания причины",
}

# Список анализов
LAB_MARKERS = [
    "total_testosterone",
    "free_testosterone",
    "shbg",
    "lh",
    "fsh",
    "estradiol",
    "prolactin",
    "psa",
    "cortisol",
    "tsh",
    "free_t4",
    "glucose",
    "insulin",
    "lipid_profile",
    "vitamin_d",
    "ferritin",
    "cbc",
    "biochemistry",
    "hba1c",
]

LAB_MARKER_LABELS = {
    "total_testosterone": "Тестостерон",
    "free_testosterone": "Тестостерон свободный",
    "shbg": "Глобулин, связывающий половые гормоны (ГСПГ)",
    "lh": "Лютеинизирующий гормон (ЛГ)",
    "fsh": "Фолликулостимулирующий гормон (ФСГ)",
    "estradiol": "Эстрадиол",
    "prolactin": "Пролактин",
    "psa": "Простат-специфический антиген общий (ПСА общий)",
    "cortisol": "Кортизол",
    "tsh": "Тиреотропный гормон (ТТГ)",
    "free_t4": "Тироксин свободный (Т4 свободный)",
    "glucose": "Глюкоза",
    "insulin": "Инсулин",
    "lipid_profile": "Липидограмма общая",
    "vitamin_d": "Витамин D, 25-гидрокси (кальциферол)",
    "ferritin": "Ферритин / железо",
    "cbc": "Клинический анализ крови (ОАК): общий анализ, лейкоформула, СОЭ",
    "biochemistry": "Биохимия крови",
    "total_protein": "Общий белок",
    "cholesterol": "Холестерин",
    "bilirubin": "Билирубин",
    "alt": "АЛТ",
    "ast": "АСТ",
    "creatinine": "Креатинин",
    "urea": "Мочевина",
    "hba1c": "Гликированный гемоглобин (HbA1c)",
}

LAB_BIOCHEMISTRY_MARKERS = [
    "total_protein",
    "glucose",
    "cholesterol",
    "bilirubin",
    "alt",
    "ast",
    "creatinine",
    "urea",
]

LAB_MARKER_GROUPS = {
    "biochemistry": LAB_BIOCHEMISTRY_MARKERS,
}

# Панели анализов после точки А
LAB_PANEL_BASIC = [
    "lh",
    "fsh",
    "estradiol",
    "total_testosterone",
    "free_testosterone",
    "shbg",
]

LAB_PANEL_EXTENDED = [
    "cbc",
    "biochemistry",
    "lipid_profile",
    "tsh",
    "total_testosterone",
    "free_testosterone",
    "shbg",
    "vitamin_d",
    "hba1c",
    "lh",
    "fsh",
    "estradiol",
    "prolactin",
    "psa",
    "cortisol",
    "free_t4",
]


def resolve_lab_panel(has_fresh_labs: str | None) -> str | None:
    value = (has_fresh_labs or "").strip().lower()
    if "базов" in value:
        return "basic"
    if "расшир" in value:
        return "extended"
    return None


def expand_lab_markers(markers: list[str]) -> list[str]:
    """Разворачивает группы (например, биохимия) в отдельные показатели."""
    expanded: list[str] = []
    for marker in markers:
        if marker in LAB_MARKER_GROUPS:
            expanded.extend(LAB_MARKER_GROUPS[marker])
        else:
            expanded.append(marker)
    return expanded


def get_lab_panel_markers(has_fresh_labs: str | None) -> list[str]:
    panel = resolve_lab_panel(has_fresh_labs)
    if panel == "basic":
        return LAB_PANEL_BASIC
    if panel == "extended":
        return LAB_PANEL_EXTENDED
    return LAB_MARKERS


def format_lab_panel_list(has_fresh_labs: str | None) -> str:
    panel = resolve_lab_panel(has_fresh_labs)
    if panel == "basic":
        title = "Базовые анализы"
    elif panel == "extended":
        title = "Расширенные анализы"
    else:
        return ""

    markers = get_lab_panel_markers(has_fresh_labs)
    lines = [f"<b>{title}:</b>"]
    for marker in markers:
        if marker in LAB_MARKER_GROUPS:
            lines.append(f"• {LAB_MARKER_LABELS[marker]}:")
            for sub in LAB_MARKER_GROUPS[marker]:
                lines.append(f"  — {LAB_MARKER_LABELS[sub]}")
        else:
            lines.append(f"• {LAB_MARKER_LABELS[marker]}")
    return "\n".join(lines)

# Слабое место в системе (после урока 2)
WEAK_SPOT_OPTIONS = [
    "hypothalamus",
    "testicles",
    "shbg",
    "free_testosterone",
    "estradiol",
    "prolactin",
    "fat",
    "receptors",
    "membrane",
    "sleep",
    "stress",
    "nutrition",
    "training",
    "recovery",
]

WEAK_SPOT_LABELS = {
    "hypothalamus": "Сигнал сверху",
    "testicles": "Яички",
    "shbg": "ГСПГ",
    "free_testosterone": "Свободный тестостерон",
    "estradiol": "Эстрадиол",
    "prolactin": "Пролактин",
    "fat": "Жир",
    "receptors": "Рецепторы",
    "membrane": "Мембрана",
    "sleep": "Сон",
    "stress": "Стресс",
    "nutrition": "Питание",
    "training": "Тренировки",
    "recovery": "Восстановление",
}

# Цепочка анализов (урок 3)
ANALYSIS_CHAIN = [
    "state",
    "symptoms",
    "total_testosterone",
    "shbg",
    "free_testosterone",
    "lh_fsh",
    "prolactin",
    "estradiol",
    "thyroid",
    "weight_glucose",
    "hypothesis",
]

ANALYSIS_CHAIN_LABELS = {
    "state": "Состояние",
    "symptoms": "Симптомы",
    "total_testosterone": "Общий тестостерон",
    "shbg": "ГСПГ",
    "free_testosterone": "Свободный тестостерон",
    "lh_fsh": "ЛГ / ФСГ",
    "prolactin": "Пролактин",
    "estradiol": "Эстрадиол",
    "thyroid": "Щитовидка",
    "weight_glucose": "Вес / глюкоза",
    "hypothesis": "Гипотеза",
}

TRAINING_DAYS = 21
COURSE_TRAINING_WEEKS = 3
TRACKING_DAYS = 90
# Второй залив анализов: 21 день обучения + 30 день трекинга
LAB_UPDATE_TRACKING_DAYS = (30, 60, 90)
DROP_THRESHOLD = 2

# Маппинг полей GetCourse → поля трекера (настраивается под аккаунт)
GETCOURSE_FIELD_MAP = {
    "user_start_at": "course_start_date",
    "lesson_1_completed_at": "lesson_1_completed",
    "start_questionnaire_submitted_at": "questionnaire_submitted",
    "name": "first_name",
    "age": "age",
    "city": "city",
    "height": "height",
    "weight": "weight",
    "waist": "waist",
    "job": "job",
    "main_request": "main_request",
    "goal_3_months": "goal_3_months",
    "has_trt": "has_trt",
    "has_fresh_labs": "has_fresh_labs",
    "weakest_area": "weakest_area",
}

GETCOURSE_METRIC_MAP = {
    "sleep": "metric_sleep",
    "energy": "metric_energy",
    "libido": "metric_libido",
    "morning_erection": "metric_morning_erection",
    "recovery": "metric_recovery",
    "motivation": "metric_motivation",
    "concentration": "metric_concentration",
    "mood": "metric_mood",
    "stress": "metric_stress",
    "daytime_wellbeing": "metric_daytime_wellbeing",
    "strength": "metric_strength",
    "fitness": "metric_fitness",
    "belly_weight": "metric_belly_weight",
    "workout_quality": "metric_workout_quality",
}

GETCOURSE_FACTOR_MAP = {
    "snoring": "factor_snoring",
    "daytime_sleepiness": "factor_daytime_sleepiness",
    "sweet_cravings": "factor_sweet_cravings",
    "alcohol": "factor_alcohol",
    "work_overload": "factor_work_overload",
    "sleep_deprivation": "factor_sleep_deprivation",
    "stress": "factor_stress",
    "training_without_recovery": "factor_training_without_recovery",
    "hard_calorie_deficit": "factor_hard_calorie_deficit",
    "excess_weight": "factor_excess_weight",
    "supplements_without_reason": "factor_supplements_without_reason",
}
