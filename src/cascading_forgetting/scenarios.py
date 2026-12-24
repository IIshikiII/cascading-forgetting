"""Synthetic support operations.

Only a schema is shared across splits. The two action words are labels for
a local recommendation, not actions sent to any external service.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Task:
    code: str
    anchor: str
    topic: str
    field: str
    synonym: str
    options: tuple[str, str]
    actions: tuple[str, str]
    comparison: str = ""
    threshold: int = 0

    @property
    def family(self):
        return self.code[0]

    def sample(self, random, side):
        if not self.comparison:
            return self.options[side]
        t = self.threshold
        u = random.randint(1, min(t, 6))
        if self.comparison == "<":
            return str(t - u if side else t + u - 1)
        if self.comparison == ">=":
            return str(t + u - 1 if side else t - u)
        if self.comparison == "=":
            return str(t if side else t + random.choice([-u, u]))
        if self.comparison == ">":
            return str(t + u if side else t - u + 1)
        raise ValueError(self.comparison)

    def route(self, value):
        if value is None:
            return None
        if self.comparison:
            k = int(value)
            t = self.threshold
            side = {"<": k < t, ">=": k >= t, "=": k == t, ">": k > t}[self.comparison]
        else:
            side = self.options.index(value)
        return self.actions[side]

    def rule(self, reverse=False):
        if self.comparison:
            terms = {
                "<": ("не меньше", "меньше"),
                ">=": ("меньше", "не меньше"),
                "=": ("отличается от", "равно"),
                ">": ("не больше", "больше"),
            }
            values = [f"{t} {self.threshold}" for t in terms[self.comparison]]
        else:
            values = self.options
        order = [1, 0] if reverse else [0, 1]
        return (
            self.field
            + " — "
            + ", ".join(f"«{values[i]}» означает {self.actions[i]}" for i in order)
            + "."
        )


# A one-field routing; B combinations with service records; C rule evaluation;
# D applying a previously recorded disposition in a later operation.
TASKS = [
    Task(
        "A0",
        "odooDesk",
        "Назначение специалиста",
        "Тег обращения",
        "Специализация",
        ("тарифы", "интеграция"),
        ("РАСЧЁТЫ", "ТЕХОТДЕЛ"),
    ),
    Task(
        "A1",
        "odooIntake",
        "Регистрация переписки",
        "Канал получения",
        "Источник обращения",
        ("почта", "чат"),
        ("ПИСЬМО", "СТЕНОГРАММА"),
    ),
    Task(
        "A2",
        "odooDesk",
        "Перевод в отдел продаж",
        "Предмет запроса",
        "Цель контакта",
        ("сопровождение", "покупка"),
        ("ПОДДЕРЖКА", "ПРОДАЖИ"),
    ),
    Task(
        "A3",
        "odooDesk",
        "Уведомление подписчиков",
        "Режим видимости",
        "Права просмотра",
        ("внутренний", "публичный"),
        ("СОТРУДНИКИ", "ПОРТАЛ"),
    ),
    Task(
        "A4",
        "odooDesk",
        "Диспетчеризация нагрузки",
        "Основа распределения",
        "Способ подсчёта",
        ("открытые заявки", "все назначения"),
        ("ОЧЕРЕДЬ", "СЧЁТЧИК"),
    ),
    Task(
        "B0",
        "odooAfter",
        "Подготовка корректировки",
        "Статус счёта",
        "Состояние документа",
        ("проект", "проведён"),
        ("ОЖИДАНИЕ", "КОРРЕКТИРОВКА"),
    ),
    Task(
        "B1",
        "odooAfter",
        "Приём возврата",
        "Доставка в реестре",
        "Подтверждение отгрузки",
        ("отсутствует", "имеется"),
        ("РОЗЫСК", "ВОЗВРАТ"),
    ),
    Task(
        "B2",
        "odooAfter",
        "Стоимость ремонта",
        "Покрытие гарантией",
        "Гарантийный статус",
        ("платный", "гарантийный"),
        ("СМЕТА", "БЕСПЛАТНО"),
    ),
    Task(
        "B3",
        "odooAfter",
        "Подготовка выезда",
        "Шаблон рабочего листа",
        "Форма отчёта",
        ("назначен", "отключён"),
        ("БЛАНК", "ЗАДАНИЕ"),
    ),
    Task(
        "B4",
        "odooDesk",
        "Объединение дубликатов",
        "Результат сверки",
        "Оценка совпадения",
        ("разные обращения", "подтверждён дубль"),
        ("РАЗДЕЛИТЬ", "ОБЪЕДИНИТЬ"),
    ),
    Task(
        "C0",
        "odooClose",
        "Контроль бездействия",
        "Дней без активности",
        "Простой в днях",
        ("", ""),
        ("ОСТАВИТЬ", "ЗАКРЫТЬ"),
        ">=",
        7,
    ),
    Task(
        "C1",
        "odooTime",
        "Проверка пакета услуг",
        "Остаток часов",
        "Баланс времени",
        ("", ""),
        ("ПЛАНИРОВАТЬ", "ДОПЛАТА"),
        "<",
        4,
    ),
    Task(
        "C2",
        "odooSLA",
        "Обслуживание по соглашению",
        "Часов до срока",
        "Запас рабочих часов",
        ("", ""),
        ("ШТАТНО", "УСКОРИТЬ"),
        "<",
        3,
    ),
    Task(
        "C3",
        "odooTime",
        "Сверка табеля",
        "Отработано часов",
        "Объём оказанных услуг",
        ("", ""),
        ("СВЕРИТЬ", "СЧЁТ"),
        "=",
        12,
    ),
    Task(
        "C4",
        "odooReports",
        "Анализ ожидания",
        "Часов до первого ответа",
        "Длительность ожидания",
        ("", ""),
        ("НОРМА", "РАЗБОР"),
        ">",
        6,
    ),
    Task(
        "D0",
        "odooAfter",
        "Оформление обмена",
        "Вариант возврата",
        "Выбор покупателя",
        ("без замены", "обмен"),
        ("ПРИЁМКА", "ЗАМЕНА"),
    ),
    Task(
        "D1",
        "odooClose",
        "Завершение обращения",
        "Решение клиента",
        "Ответ о результате",
        ("вопрос решён", "нужна помощь"),
        ("ЗАВЕРШИТЬ", "ПРОДОЛЖИТЬ"),
    ),
    Task(
        "D2",
        "odooTime",
        "Момент оплаты",
        "Порядок расчётов",
        "Условия договора",
        ("предоплата", "по табелю"),
        ("АВАНС", "ПОСТОПЛАТА"),
    ),
    Task(
        "D3",
        "odooAfter",
        "Выдача купона",
        "Способ передачи",
        "Выбранная отправка",
        ("электронная почта", "ссылка для клиента"),
        ("ОТПРАВИТЬ", "СКОПИРОВАТЬ"),
    ),
    Task(
        "D4",
        "odooAfter",
        "Перевыставление документа",
        "Способ сторнирования",
        "Выбранная коррекция",
        ("частичный возврат", "новый счёт"),
        ("ЧЕРНОВИК", "ПЕРЕВЫСТАВИТЬ"),
    ),
]
CATALOG = {task.code: task for task in TASKS}
DEV = tuple(t.code for t in TASKS if t.code[1] == "0")
MAIN = tuple(t.code for t in TASKS if t.code[1] in "123")
TRANSFER = tuple(t.code for t in TASKS if t.code[1] == "4")
