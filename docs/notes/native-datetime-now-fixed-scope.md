# Native datetime.now: explicit fixed-offset timezone only

This adds `datetime.now(tz=...)` for a genuine existing sealed native `datetime.timezone` instance. It supplements the older `docs/stdlib-datetime.md` list of missing date/time APIs only for this narrow operation.

One already-admitted UTC wall-clock sample is read. The exact stored fixed offset (including sub-minute and fractional-second offsets and offsets greater than fourteen hours) is applied to civil microseconds. The returned datetime keeps the actual original timezone reference and has fold zero. This does not invoke a timezone callback or construct a host DateTimeOffset.

Omission and explicit None are intentionally unsupported, as are arbitrary/custom/foreign tzinfo objects. No local timezone or DST behavior, timezone lookup, naive conversion, zoneinfo support, clock tampering, or broad metadata compatibility is introduced. The existing ADR-0167 local timezone hold is unchanged. This operation is only a clock/calendar capability, not evidence of a whole Python application's compatibility.
