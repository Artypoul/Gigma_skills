# Локальный SQLite MCP: сценарий агента

Область применения: только синтетические данные в локальном доверенном
контуре. Не загружай реальные ФИО, табели, credentials или документы в этот
сервис. Подключение нативного клиента/production не считается проверенным.
Это маршрутизация к уже реализованным инструментам; не выдумывай команды
и не подменяй подтверждение вызовом модели.

## 1. Оцифровка полного списка льготников

- Если пользователь передал новый список, попроси доверенного локального
  оператора зарегистрировать его через admin register-roster-list (sourceKey,
  sourceRef, scope: year/category/mealType/start/end, students: name/class,
  необязательные rowKey и namespace+externalId, actors).
  Для исходного XLSX используется admin register-roster.
  Это полный снимок состава за период, не дописывание строк из доноров.
- Вызови list_sources с kind=roster. Выбери точный sourceVersionId по
  согласованному периоду и охвату. При нескольких кандидатах не угадывай.
- Вызови prepare_roster_import({sourceVersionId}). Покажи количество строк
  и issues. get_import_issues даёт обезличенную постраничную диагностику.
  Доверенный оператор/проверяющий получает preview-import.
  Отдельный проверяющий вызывает admin approve-import с importId, planHash.
- Только после получения настоящего approvalId вызови commit_import с
  importId, planHash, approvalId и уникальным idempotencyKey.
- Проверь list_rosters, get_roster (versionId, offset, limit), get_run.
  Не утверждай, что names доступны в MCP: он выдаёт IDs и статусы без ФИО.
  ФИО проверяет доверенный локальный оператор в preview.

## 2. Месячный учёт

- Выбери утверждённую roster version через list_rosters, не создавай новый
  список каждый месяц. Если подключены folder tools, используй разрешённый
  rootId: list_local_folders → scan_local_folder → get_folder_scan →
  select_attendance_files(scanId,rosterId,start,end) → get_file_selection и
  get_selection_coverage. Не выбирай по именам файлов; показывай missing,
  conflict, unsupported и неизвестные структуры. Покрытие класса/даты ещё
  не доказывает посещаемость каждого ученика. Доверенный host делает
  review-folder-selection и register-folder-selection с точным hash,
  подтверждёнными легендами, исключениями, календарём и ACL. STALE_SELECTION
  требует нового сканирования; незавершённый обход не допускается к записи.
  Для нового реестра select_roster_file → trusted review-folder-scan →
  register-folder-roster. Не пополняй реестр из доноров.
  Ранее зарегистрированные табели и ручные admin register-month / register-month-batch
  остаются поддержанным нижним уровнем.
- list_sources(kind=month) → prepare_attendance_import → trusted preview
  → отдельная approve-import → commit_import. Сохрани ключ повтора.
  Версия journal принадлежит точному rosterId и периоду.
- get_month_journal (versionId, offset, limit) читает только проверенную
  сетку, get_class_summary даёт группировку по фактическому классу на дату,
  включая несопоставленные строки. Сверяй absences, visits, meals, unknown,
  conflicts и comparison. Не считай контроль столовой источником пропусков.

## 3. Корректировки и сверка

- Новые прямые факты, контроль, календарь и конкретные корректировки
  регистрирует доверенный operator через admin register-meal-evidence
  (baseJournalId, sourceRef, updates, actors). Обновляются только явно
  заданные поля/ученик-даты; история сохранена.
- list_sources(kind=month) → prepare_meal_evidence → отдельная approval
  → commit_import. При STALE_EVIDENCE_BASE перечитай актуальный журнал,
  не перезаписывай его устаревшей корректировкой.
- verification-pending означает, что версия записана, но не проверена:
  оригинальный оператор вызывает verify_import(importId) либо повторяет
  точный commit_import с прежним ключом. Не создавай второй журнал.
- При partial, difference, different-scope, verified-no-control явно
  покажи статус и причины. Не объявляй месяц закрытым.

## 4. Экспорт

- Только доверенный host регистрирует копию (admin register-copy). Не
  используй донор и не редактируй оригинальный файл.
- prepare_export({journalId,targetId}) → отдельный admin approve-export
  → apply_export({planId,planHash,approvalId,idempotencyKey})
  → get_export_run({operationId}). Убедись, что status=verified; journalStatus
  отдельно показывает бизнес-результат.
- При effect_unknown не повторяй внешнюю запись. Отдельный проверяющий
  подтверждает settlement и выполняет admin recover-export. При неясном
  результате оставь блокировку и сообщи точный блокер.

Admin-команды не являются MCP-инструментами. Если доверенный host не может
их выполнить, это реальный блокер: сообщи, что нужно зарегистрировать или
утвердить, не придумывай sourceVersionId/approvalId и не обращайся к SQLite
напрямую. При отсутствии MCP допускается только предусмотренный основным
скиллом режим анализа/проверки доступных синтетических файлов; не выдавай
его за выполнение SQLite-операции.
