"""Окно настроек: хоткеи, провайдер перевода, остановка курсора, геометрия, очистка кэша."""

import logging
from dataclasses import replace

from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from babylonian_eye.cache import TranslationCache
from babylonian_eye.config import Config
from babylonian_eye.hotkeys import parse_hotkey


logger = logging.getLogger(__name__)

PROVIDER_GOOGLE = "google"
PROVIDER_OPENAI_COMPAT = "openai_compat"

PROVIDER_LABELS = (
    (PROVIDER_GOOGLE, "Google Translate"),
    (PROVIDER_OPENAI_COMPAT, "OpenAI-совместимый API"),
)


def _format_size(size_bytes: int) -> str:
    if size_bytes < 1024:
        return f"{size_bytes} Б"
    if size_bytes < 1024 * 1024:
        return f"{size_bytes / 1024:.1f} КБ"
    return f"{size_bytes / (1024 * 1024):.1f} МБ"


class SettingsWindow(QDialog):
    """Диалог настроек приложения.

    Поля сгруппированы по разделам: хоткеи, провайдер перевода, время
    остановки курсора, геометрия рамки линзы, кэш. Диалог не записывает
    `config.toml` самостоятельно: итоговая конфигурация возвращается методом
    `collect_config`, сохранение выполняет вызывающий код.
    """

    def __init__(
        self,
        config: Config,
        cache: TranslationCache | None = None,
        parent: QWidget | None = None,
    ) -> None:
        """Создать окно настроек с значениями из конфигурации.

        Args:
            config: Текущая конфигурация приложения.
            cache: Кэш переводов для кнопки «Очистить кэш».
            parent: Родительский виджет.
        """
        super().__init__(parent)
        self._config = config
        self._cache = cache
        self.setWindowTitle("babylonian_eye — настройки")
        self.setMinimumWidth(460)

        layout = QVBoxLayout(self)

        hotkeys_group = QGroupBox("Хоткеи")
        hotkeys_form = QFormLayout(hotkeys_group)
        self.hotkey_toggle_edit = QLineEdit(config.hotkey_toggle_lens)
        self.hotkey_refresh_edit = QLineEdit(config.hotkey_refresh)
        self.hotkey_region_edit = QLineEdit(config.hotkey_region)
        hotkeys_form.addRow("Показать/скрыть линзу:", self.hotkey_toggle_edit)
        hotkeys_form.addRow("Обновить перевод:", self.hotkey_refresh_edit)
        hotkeys_form.addRow("Выделить область:", self.hotkey_region_edit)
        layout.addWidget(hotkeys_group)

        provider_group = QGroupBox("Провайдер перевода")
        provider_form = QFormLayout(provider_group)
        self.provider_combo = QComboBox()
        for provider_id, label in PROVIDER_LABELS:
            self.provider_combo.addItem(label, provider_id)
        index = self.provider_combo.findData(config.provider)
        self.provider_combo.setCurrentIndex(index if index >= 0 else 0)
        provider_form.addRow("Провайдер:", self.provider_combo)
        self.llm_base_url_edit = QLineEdit(config.llm_base_url)
        self.llm_base_url_edit.setPlaceholderText("https://api.example.com/v1")
        self.llm_model_edit = QLineEdit(config.llm_model)
        self.llm_model_edit.setPlaceholderText("Название модели")
        self.llm_api_key_edit = QLineEdit()
        self.llm_api_key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        if config.llm_api_key:
            self.llm_api_key_edit.setPlaceholderText("Ключ сохранён; оставьте пустым, чтобы не менять")
        else:
            self.llm_api_key_edit.setPlaceholderText("API-ключ")
        provider_form.addRow("Базовый URL:", self.llm_base_url_edit)
        provider_form.addRow("Модель:", self.llm_model_edit)
        provider_form.addRow("API-ключ:", self.llm_api_key_edit)
        layout.addWidget(provider_group)
        self.provider_combo.currentIndexChanged.connect(self._update_provider_fields)
        self._update_provider_fields()

        behavior_group = QGroupBox("Поведение")
        behavior_form = QFormLayout(behavior_group)
        self.dwell_spin = QSpinBox()
        self.dwell_spin.setRange(50, 10000)
        self.dwell_spin.setSingleStep(50)
        self.dwell_spin.setSuffix(" мс")
        self.dwell_spin.setValue(max(50, config.dwell_ms))
        behavior_form.addRow("Остановка курсора:", self.dwell_spin)
        layout.addWidget(behavior_group)

        geometry_group = QGroupBox("Геометрия рамки линзы")
        geometry_form = QFormLayout(geometry_group)
        self.lens_x_spin = QSpinBox()
        self.lens_x_spin.setRange(-10000, 10000)
        self.lens_x_spin.setValue(config.lens_x)
        self.lens_y_spin = QSpinBox()
        self.lens_y_spin.setRange(-10000, 10000)
        self.lens_y_spin.setValue(config.lens_y)
        self.lens_width_spin = QSpinBox()
        self.lens_width_spin.setRange(1, 10000)
        self.lens_width_spin.setValue(config.lens_width)
        self.lens_height_spin = QSpinBox()
        self.lens_height_spin.setRange(1, 10000)
        self.lens_height_spin.setValue(config.lens_height)
        geometry_form.addRow("X:", self.lens_x_spin)
        geometry_form.addRow("Y:", self.lens_y_spin)
        geometry_form.addRow("Ширина:", self.lens_width_spin)
        geometry_form.addRow("Высота:", self.lens_height_spin)
        layout.addWidget(geometry_group)

        cache_group = QGroupBox("Кэш переводов")
        cache_layout = QHBoxLayout(cache_group)
        self.cache_status_label = QLabel(self._cache_status_text())
        self.clear_cache_button = QPushButton("Очистить кэш")
        self.clear_cache_button.setEnabled(cache is not None)
        self.clear_cache_button.clicked.connect(self.clear_cache)
        cache_layout.addWidget(self.cache_status_label)
        cache_layout.addStretch(1)
        cache_layout.addWidget(self.clear_cache_button)
        layout.addWidget(cache_group)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Сохранить")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("Отмена")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _update_provider_fields(self) -> None:
        enabled = self.provider_combo.currentData() == PROVIDER_OPENAI_COMPAT
        for widget in (self.llm_base_url_edit, self.llm_model_edit, self.llm_api_key_edit):
            widget.setEnabled(enabled)

    def _cache_status_text(self) -> str:
        if self._cache is None:
            return "Кэш недоступен"
        return f"Записей: {self._cache.entry_count()}, размер: {_format_size(self._cache.size_bytes())}"

    def clear_cache(self) -> None:
        """Очистить кэш переводов и обновить подпись состояния."""
        if self._cache is None:
            return
        self._cache.clear()
        logger.info("Кэш переводов очищен через окно настроек")
        self.cache_status_label.setText(f"Кэш очищен. {self._cache_status_text()}")

    def validation_errors(self) -> list[str]:
        """Проверить корректность введённых хоткеев.

        Returns:
            Список сообщений об ошибках; пустой список означает, что ошибок нет.
        """
        errors: list[str] = []
        edits = (
            ("Показать/скрыть линзу", self.hotkey_toggle_edit),
            ("Обновить перевод", self.hotkey_refresh_edit),
            ("Выделить область", self.hotkey_region_edit),
        )
        seen: dict[tuple[int, int], str] = {}
        for label, edit in edits:
            sequence = edit.text().strip()
            try:
                combination = parse_hotkey(sequence)
            except ValueError as exc:
                errors.append(f"{label}: {exc}")
                continue
            if combination in seen:
                errors.append(f"{label}: комбинация {sequence} совпадает с «{seen[combination]}»")
            else:
                seen[combination] = label
        return errors

    def collect_config(self) -> Config:
        """Собрать конфигурацию с учётом значений полей диалога.

        Пустое поле API-ключа сохраняет ранее заданный ключ из конфигурации.

        Returns:
            Новый экземпляр `Config`.
        """
        api_key = self.llm_api_key_edit.text().strip() or self._config.llm_api_key
        return replace(
            self._config,
            hotkey_toggle_lens=self.hotkey_toggle_edit.text().strip(),
            hotkey_refresh=self.hotkey_refresh_edit.text().strip(),
            hotkey_region=self.hotkey_region_edit.text().strip(),
            provider=str(self.provider_combo.currentData()),
            llm_base_url=self.llm_base_url_edit.text().strip(),
            llm_model=self.llm_model_edit.text().strip(),
            llm_api_key=api_key,
            dwell_ms=self.dwell_spin.value(),
            lens_x=self.lens_x_spin.value(),
            lens_y=self.lens_y_spin.value(),
            lens_width=self.lens_width_spin.value(),
            lens_height=self.lens_height_spin.value(),
        )

    def accept(self) -> None:
        """Проверить хоткеи и закрыть диалог с результатом «Сохранить»."""
        errors = self.validation_errors()
        if errors:
            QMessageBox.warning(self, "Настройки", "\n".join(errors))
            return
        super().accept()


__all__ = [
    "PROVIDER_GOOGLE",
    "PROVIDER_LABELS",
    "PROVIDER_OPENAI_COMPAT",
    "SettingsWindow",
]
