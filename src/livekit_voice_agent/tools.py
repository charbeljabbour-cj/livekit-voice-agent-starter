"""Synthetic customer order-status and service appointment scheduling backend."""

from __future__ import annotations

from livekit_voice_agent.schemas import AppointmentSlot, BookedAppointment, OrderStatus


class OrderAndSchedulingService:
    """In-memory synthetic service backing voice-agent tool calls."""

    def __init__(self) -> None:
        self._orders: dict[str, OrderStatus] = {
            "ORD-1042": OrderStatus(
                order_id="ORD-1042",
                item_summary="Smart Heat Pump Water Heater",
                status="in_transit",
                carrier="Harbor Freight Express",
                estimated_delivery="2026-12-18",
            ),
            "ORD-2088": OrderStatus(
                order_id="ORD-2088",
                item_summary="Commercial Air Filtration Unit",
                status="ready_for_installation",
                carrier="Northwind Logistics",
                estimated_delivery="2026-12-15",
            ),
            "ORD-3015": OrderStatus(
                order_id="ORD-3015",
                item_summary="Induction Cooktop 36-inch",
                status="delayed_at_hub",
                carrier="Meridian Parcel",
                estimated_delivery="2026-12-22",
            ),
        }
        self._slots: dict[str, AppointmentSlot] = {
            "SLOT-AM-1": AppointmentSlot(
                slot_id="SLOT-AM-1", date="2026-12-16", window="09:00-11:00", available=True
            ),
            "SLOT-PM-1": AppointmentSlot(
                slot_id="SLOT-PM-1", date="2026-12-16", window="14:00-16:00", available=True
            ),
            "SLOT-AM-2": AppointmentSlot(
                slot_id="SLOT-AM-2", date="2026-12-17", window="10:00-12:00", available=True
            ),
        }
        self._appointments: dict[str, BookedAppointment] = {
            "APT-208": BookedAppointment(
                appointment_id="APT-208",
                order_id="ORD-2088",
                slot_id="SLOT-AM-1",
                date="2026-12-16",
                window="09:00-11:00",
                status="confirmed",
            )
        }
        self._slots["SLOT-AM-1"] = self._slots["SLOT-AM-1"].model_copy(update={"available": False})
        self._counter = 300

    def lookup_order_status(self, order_id: str) -> dict[str, object]:
        normalized = order_id.strip().upper()
        record = self._orders.get(normalized)
        if record is None:
            return {"found": False, "order_id": normalized, "message": "Order ID not found."}
        return {"found": True, **record.model_dump()}

    def list_available_slots(self) -> dict[str, object]:
        available = [slot.model_dump() for slot in self._slots.values() if slot.available]
        return {"count": len(available), "slots": available}

    def book_appointment(self, *, order_id: str, slot_id: str) -> dict[str, object]:
        norm_order = order_id.strip().upper()
        norm_slot = slot_id.strip().upper()
        if norm_order not in self._orders:
            return {"booked": False, "error": f"Unknown order '{norm_order}'."}
        slot = self._slots.get(norm_slot)
        if slot is None or not slot.available:
            return {"booked": False, "error": f"Slot '{norm_slot}' is unavailable."}

        self._slots[norm_slot] = slot.model_copy(update={"available": False})
        self._counter += 1
        appt_id = f"APT-{self._counter}"
        appt = BookedAppointment(
            appointment_id=appt_id,
            order_id=norm_order,
            slot_id=norm_slot,
            date=slot.date,
            window=slot.window,
            status="confirmed",
        )
        self._appointments[appt_id] = appt
        return {"booked": True, **appt.model_dump()}

    def reschedule_appointment(self, *, appointment_id: str, new_slot_id: str) -> dict[str, object]:
        norm_appt = appointment_id.strip().upper()
        norm_slot = new_slot_id.strip().upper()
        existing = self._appointments.get(norm_appt)
        if existing is None:
            return {"rescheduled": False, "error": f"Unknown appointment '{norm_appt}'."}
        target = self._slots.get(norm_slot)
        if target is None or not target.available:
            return {"rescheduled": False, "error": f"Slot '{norm_slot}' is unavailable."}

        old_slot = self._slots.get(existing.slot_id)
        if old_slot is not None:
            self._slots[existing.slot_id] = old_slot.model_copy(update={"available": True})
        self._slots[norm_slot] = target.model_copy(update={"available": False})

        updated = existing.model_copy(
            update={
                "slot_id": norm_slot,
                "date": target.date,
                "window": target.window,
                "status": "rescheduled",
            }
        )
        self._appointments[norm_appt] = updated
        return {"rescheduled": True, **updated.model_dump()}
