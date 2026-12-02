# R1 · Заметки и решения (среда агентов, Ф1)

- **Дата:** 2026-10-24 · **Фаза:** Ф1 · **Статус:** ✅.

## Цель
Надёжная, расширяемая, наблюдаемая среда исполнения произвольных агентов.

## Объём
- Реестр агентов-плагинов; hardened-песочница; LLM-шлюз с lease/квотами/аудитом;
  персистентные запуски; менеджмент тома.

## Принятые решения (ADR)
- [ADR-0005](../../adr/ADR-0005-sandbox-protocol.md) — песочница через протокол, без bind-mount.
- [ADR-0006](../../adr/ADR-0006-llm-gateway-lease.md) — шлюз с lease/квотами/аудитом.
- [ADR-0007](../../adr/ADR-0007-agent-manifest.md) — реестр агентов как манифест.

## Свидетельства
- Коммиты 24.10: `feat(Ф1.3)` leases/audit/quota, `feat(Ф1.4)` persistent runs,
  `feat(Ф1.5)` volume scratch/GC, `docs: tests strictly before implementation`.

## Связанные документы
- [`ARCHITECTURE.md`](ARCHITECTURE.md), [`IMPLEMENTATION.md`](IMPLEMENTATION.md).
