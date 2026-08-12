from aiogram.fsm.state import State, StatesGroup


class RegistrationStates(StatesGroup):
    waiting_email = State()


class CheckinStates(StatesGroup):
    sleep = State()
    energy = State()
    libido = State()
    morning_erection = State()
    recovery = State()
    stress = State()
    training = State()
    nutrition = State()
    alcohol = State()
    weight = State()
    waist = State()
    overall_wellbeing = State()
    improved = State()
    worsened = State()
    main_question = State()
    factors = State()


class LabStates(StatesGroup):
    choosing_marker = State()
    entering_value = State()
    entering_date = State()
    entering_lab = State()
    entering_comment = State()
    fresh_labs_question = State()
    lab_update_question = State()


class LessonStates(StatesGroup):
    weak_spot = State()
    analysis_chain = State()
    chat_question = State()


class AdminStates(StatesGroup):
    in_panel = State()
    managing_admins = State()
    adding_admin = State()
    removing_admin = State()
