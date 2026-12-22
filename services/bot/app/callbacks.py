"""CallbackData-фабрики для inline-кнопок."""
from __future__ import annotations

from aiogram.filters.callback_data import CallbackData


class CarCB(CallbackData, prefix="car"):
    action: str  # view | delete | delete_confirm
    car_id: int


class NewDriverCB(CallbackData, prefix="newdrv"):
    action: str  # pick_car
    car_id: int


class DriverCB(CallbackData, prefix="drv"):
    action: str  # view | fire | fire_confirm | list_active | list_fired
    driver_id: int = 0  # 0 — для действий над списком


class ScheduleCB(CallbackData, prefix="sched"):
    action: str  # pick_driver | set_period | start_today | start_tomorrow
    driver_id: int
    # Период (daily/weekly/monthly/custom) — только для set_period.
    # ОБЯЗАТЕЛЬНО Optional: пустое поле пакуется как хвостовой разделитель
    # ("sched:pick_driver:1:"), а при распаковке aiogram отдаёт None. Для
    # не-опционального str это ValidationError → фильтр молча не срабатывает,
    # и хендлер не вызывается вообще (без единой строчки в логе).
    value: str | None = None


class PaymentCB(CallbackData, prefix="pay"):
    action: str  # confirm | retry


class ReportCB(CallbackData, prefix="rep"):
    kind: str  # cars | upcoming | by_driver | by_car



class AlertCB(CallbackData, prefix="alr"):
    """Действия по карточке алерта. Набор кнопок зависит от типа (plan/05)."""

    action: str  # block | block_ask | cancel | unblock | retry | ack | maint_done
    alert_id: int = 0
    car_id: int = 0


class ArmCB(CallbackData, prefix="arm"):
    """Взведённая (ожидающая) блокировка: отмена ожидания.

    Отдельно от AlertCB, чтобы не менять формат пака её кнопок. Несёт id самой
    команды (`cmd_id`), т.к. отменяем конкретную ожидающую команду.
    """

    action: str  # cancel
    car_id: int = 0
    cmd_id: int = 0


class FineCB(CallbackData, prefix="fine"):
    """Штрафы: карточка, страницы списка, отметка об оплате.

    Отдельно от FleetCB, потому что карточку открывает и водитель, а весь
    fleet-роутер закрыт фильтром администратора.

    `scope` — откуда взят список для листания: машина, парк, свои штрафы или
    конкретный алерт. Пустым не бывает никогда: пустая строка упаковалась бы
    хвостовым разделителем и сломала разбор (см. ScheduleCB).
    """

    action: str
    fine_id: int = 0
    scope: str = "car"
    ref_id: int = 0
    page: int = 0


class FleetCB(CallbackData, prefix="flt"):
    """Телеметрия, трекер, штрафы и ТО по конкретной машине."""

    action: str  # state | tracker | tracker_set | fines | fine_add | maint | maint_set | maint_done
    car_id: int = 0
    obj_id: int = 0


class AnnouncementCB(CallbackData, prefix="ann"):
    """Объявления: страницы истории, карточка, публикация и удаление."""

    action: str  # page | card | new | send | cancel | delete | delete_confirm
    ann_id: int = 0
    page: int = 0


class DocCB(CallbackData, prefix="doc"):
    """Документы: выбор машины, список, открытие файла, загрузка, удаление.

    `car_id=0` — общие документы парка (id машин начинаются с 1).
    """

    action: str  # owners | list | open | add | delete | delete_confirm | delete_cancel
    car_id: int = 0
    doc_id: int = 0


class PhotoCB(CallbackData, prefix="ph"):
    """Фотоконтроль: сдача водителем и просмотр осмотров админом."""

    action: str  # start | ok | issues | drivers | driver | past | open
    driver_id: int = 0
    insp_id: int = 0
