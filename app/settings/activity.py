"""Backend-owned collection and detail-retention preferences."""
DEFAULT_ENABLED = True
RETENTION_DAYS = (0, 90, 365, 730, 1825)


class ActivitySettings:
    def __init__(self, store):
        self._store = store
        self.on_change = []
        self.on_before_change = []

    @property
    def enabled(self):
        value = self._store.app_get('activity_enabled', DEFAULT_ENABLED) if self._store else DEFAULT_ENABLED
        return str(value).lower() not in ('false', '0', 'off')

    @enabled.setter
    def enabled(self, value):
        previous = self.enabled
        if bool(value) != previous:
            for callback in self.on_before_change:
                callback()
        if self._store:
            self._store.app_set('activity_enabled', bool(value))
        if self.enabled != previous:
            for callback in self.on_change:
                callback()

    @property
    def diagnostics_enabled(self):
        value = self._store.app_get('activity_diagnostics', True) if self._store else True
        return str(value).lower() not in ('false', '0', 'off')

    @diagnostics_enabled.setter
    def diagnostics_enabled(self, value):
        if self._store:
            self._store.app_set('activity_diagnostics', bool(value))

    @property
    def retention_days(self):
        try:
            value = int(self._store.app_get('activity_retention_days', 0)) if self._store else 0
        except (ValueError, TypeError):
            return 0
        return value if value in RETENTION_DAYS else 0

    @retention_days.setter
    def retention_days(self, value):
        if value not in RETENTION_DAYS:
            raise ValueError('Unsupported history retention')
        if self._store:
            self._store.app_set('activity_retention_days', value)
