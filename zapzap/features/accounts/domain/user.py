from __future__ import annotations

import logging
import math
from os import environ
from typing import Any

from zapzap.core.config.database import Database
from zapzap.core.config.settings_manager import SettingsManager


logger = logging.getLogger(__name__)
DEFAULT_ZOOM_FACTOR = 1.0
MIN_ZOOM_FACTOR = 0.25
MAX_ZOOM_FACTOR = 5.0


def normalize_zoom_factor(value: Any) -> tuple[float, bool]:
    """Return a finite zoom factor accepted by QWebEngineView."""
    try:
        zoom = float(value)
    except (TypeError, ValueError, OverflowError):
        return DEFAULT_ZOOM_FACTOR, False
    if not math.isfinite(zoom) or not MIN_ZOOM_FACTOR <= zoom <= MAX_ZOOM_FACTOR:
        return DEFAULT_ZOOM_FACTOR, False
    return zoom, True


def apply_zoom_factor(view: Any, value: Any) -> float:
    """Apply zoom without allowing a corrupt value or Qt failure to escape."""
    zoom, _valid = normalize_zoom_factor(value)
    try:
        view.setZoomFactor(zoom)
        return zoom
    except Exception:
        logger.exception(
            "Failed to apply the account zoom factor; falling back to 100 percent"
        )

    try:
        view.setZoomFactor(DEFAULT_ZOOM_FACTOR)
    except Exception:
        logger.exception(
            "Failed to apply the account zoom fallback; continuing with "
            "the current Qt value"
        )
    return DEFAULT_ZOOM_FACTOR


class User:

    USER_DEFAULT = 'storage-whats'

    _table_name = "users"
    _fields = {
        "id": "INTEGER PRIMARY KEY AUTOINCREMENT",
        "name": "TEXT NOT NULL",
        "icon": "TEXT",
        "enable": "INTEGER DEFAULT 1",
        "zoomFactor": "REAL DEFAULT 1.0"
    }

    def __init__(self, id='', name='', icon='', enable=True, zoomFactor=1.0) -> None:
        self._id = id
        self._name = name
        self._icon = icon
        self._enable = enable
        self._zoomFactor = zoomFactor

    @property
    def id(self):
        return User.USER_DEFAULT if self._id == 1 else self._id

    @id.setter
    def id(self, value):
        self._id = value

    @property
    def name(self):
        return self._name

    @name.setter
    def name(self, value):
        self._name = value
        self._persist()

    @property
    def icon(self):
        return self._icon

    @icon.setter
    def icon(self, value):
        self._icon = value
        self._persist()

    @property
    def enable(self):
        return self._enable

    @enable.setter
    def enable(self, value):
        self._enable = value
        self._persist()

    @property
    def zoomFactor(self):
        zoom, valid = normalize_zoom_factor(self._zoomFactor)
        if not valid:
            logger.warning(
                "Invalid stored account zoom factor; replacing it with 100 percent"
            )
            self._zoomFactor = zoom
            self._persist()
        return zoom

    @zoomFactor.setter
    def zoomFactor(self, value):
        zoom, valid = normalize_zoom_factor(value)
        if not valid:
            logger.warning(
                "Invalid account zoom factor; storing 100 percent"
            )
        self._zoomFactor = zoom
        self._persist()

    def __str__(self):
        return f"User(id={self.id}, name={self.name}, enable={self.enable}, zoomFactor={self.zoomFactor})"

    def _persist(self):
        """Persistir as alterações no banco de dados."""
        if self._id:
            self.update(self)

    def save(self):
        if self._id:
            User.update(self)  # Se o ID existir, faz o update
        else:
            # Caso contrário, faz o create (inserção)
            new_user = User.create(self)
            self._id = new_user.id  # Atualiza o ID com o valor gerado pelo banco

    def remove(self):
        if self._id:
            User.delete(self._id)

    @classmethod
    def _ensure_table_exists(cls):
        """Verifica se a tabela existe; cria-a se não existir."""
        try:
            conn = Database.connect_db()
            cursor = conn.cursor()
            fields_def = ", ".join(
                [f'"{field}" {dtype}' for field, dtype in cls._fields.items()])
            SQL = f"""CREATE TABLE IF NOT EXISTS "{
                cls._table_name}" ({fields_def});"""
            cursor.execute(SQL)
            conn.commit()
        except Exception as e:
            logger.warning(f"Erro ao verificar/criar a tabela {cls._table_name}: {e}")
        finally:
            conn.close()

    @staticmethod
    def create(user):
        User._ensure_table_exists()
        try:
            conn = Database.connect_db()
            cursor = conn.cursor()
            fields = ", ".join(["name", "icon", "enable", "zoomFactor"])
            placeholders = ", ".join(["?"] * 4)
            SQL = f"""INSERT INTO {User._table_name}
                ({fields}) VALUES ({placeholders});"""
            cursor.execute(SQL, [user.name, user.icon,
                           int(user.enable), user.zoomFactor])
            conn.commit()
            id = cursor.execute("SELECT last_insert_rowid()").fetchone()[0]
            return User.select_by_id(id)
        except Exception as e:
            logger.warning("Account database operation failed: %s", e)
        finally:
            conn.close()

    @staticmethod
    def update(user):
        User._ensure_table_exists()
        try:
            id = 1 if user._id == 'storage-whats' else user._id
            conn = Database.connect_db()
            cursor = conn.cursor()
            fields = "name=?, icon=?, enable=?, zoomFactor=?"
            SQL = f"""UPDATE {User._table_name} SET {fields} WHERE id=?;"""
            cursor.execute(SQL, [user.name, user.icon, int(
                user.enable), user.zoomFactor, id])
            conn.commit()
        except Exception as e:
            logger.warning("Account database operation failed: %s", e)
        finally:
            conn.close()

    @staticmethod
    def select():
        User._ensure_table_exists()
        users = []
        try:
            conn = Database.connect_db()
            cursor = conn.cursor()
            SQL = f"""SELECT * FROM {User._table_name} ;"""
            cursor.execute(SQL)
            rows = cursor.fetchall()
            for row in rows:
                users.append(
                    User(row[0], row[1], row[2], bool(row[3]), row[4]))
        except Exception as e:
            logger.warning("Account database operation failed: %s", e)
        finally:
            conn.close()
        return users

    @staticmethod
    def select_by_id(id):
        User._ensure_table_exists()
        try:
            conn = Database.connect_db()
            cursor = conn.cursor()
            SQL = f"""SELECT * FROM {User._table_name} WHERE id = ?;"""
            cursor.execute(SQL, [id])
            row = cursor.fetchone()
            if row:
                return User(row[0], row[1], row[2], bool(row[3]), row[4])
        except Exception as e:
            logger.warning("Account database operation failed: %s", e)
        finally:
            conn.close()

    @staticmethod
    def delete(id):
        User._ensure_table_exists()
        try:
            conn = Database.connect_db()
            cursor = conn.cursor()
            SQL = f"""DELETE FROM {User._table_name} WHERE id = ?;"""
            cursor.execute(SQL, [id])
            conn.commit()
        except Exception as e:
            logger.warning("Account database operation failed: %s", e)
        finally:
            conn.close()

    @staticmethod
    def count_users():
        """Retorna a quantidade de usuários salvos no banco de dados."""
        User._ensure_table_exists()
        try:
            conn = Database.connect_db()
            cursor = conn.cursor()
            SQL = f"""SELECT COUNT(*) FROM {User._table_name};"""
            cursor.execute(SQL)
            count = cursor.fetchone()[0]
            return count
        except Exception as e:
            logger.warning(f"Erro ao contar os usuários: {e}")
            return 0
        finally:
            conn.close()

    @staticmethod
    def is_single_process_mode() -> bool:
        """Return whether QtWebEngine single-process mode is active or configured."""
        if bool(SettingsManager.get("performance/single_process", False)):
            return True
        for raw_flags in (
            environ.get("QTWEBENGINE_CHROMIUM_FLAGS", ""),
            SettingsManager.get("QTWEBENGINE_CHROMIUM_FLAGS", ""),
        ):
            if isinstance(raw_flags, str) and "--single-process" in raw_flags.split():
                return True
        return False

    @staticmethod
    def user_limit() -> int:
        """Return the effective maximum number of accounts allowed."""
        if User.is_single_process_mode():
            return 1
        from zapzap import LIMITE_USERS
        return int(SettingsManager.get("users/size", LIMITE_USERS))

    @staticmethod
    def create_new_user(name='', icon=None):
        """
        Cria e retorna um novo usuário se o limite de usuários cadastrados não for excedido.
        O ícone é gerado automaticamente se não for fornecido.

        Args:
            name (str): Nome do usuário. Padrão é string vazia.
            icon (str): SVG ou foto incorporada do usuário. Gerado automaticamente se None.
            LIMITE_USERS (int): Limite máximo de usuários permitidos. Padrão é 10.

        Returns:
            User | None: Retorna o novo usuário se criado; caso contrário, retorna None.
        """
        # Verifica o número de usuários cadastrados
        limit = User.user_limit()
        if User.count_users() >= limit:
            logger.warning(f"""Limite de {
                  limit} usuários atingido. Não é possível criar mais usuários.""")
            return None

        # Define o ícone, se necessário
        if icon is None:
            from zapzap.assets.icons.user_icon import UserIcon
            icon = UserIcon.get_new_icon_svg()

        # Cria e salva o novo usuário
        new_user = User(name=name, icon=icon)
        new_user.save()
        return new_user
