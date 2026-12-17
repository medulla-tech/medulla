# SPDX-FileCopyrightText: 2026 Siveo <support@siveo.net>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Replacement for sqlalchemy.orm.create_session(), removed in SQLAlchemy 2.0.

The 1.x create_session() returned an "autocommit" session: no transaction
was held between operations, every flush() and every write statement was
committed immediately unless an explicit begin() was in progress, and the
engine was found through the bound MetaData of the tables involved.

AutocommitSession reproduces that behaviour on top of the 2.0 Session.
Engines are associated with a MetaData through bind_metadata(), which
replaces MetaData(engine) / metadata.bind = engine.
"""

import weakref

from sqlalchemy import inspect
from sqlalchemy.exc import DBAPIError, UnboundExecutionError
from sqlalchemy.orm import Session, scoped_session
from sqlalchemy.sql.util import find_tables

_metadata_binds = weakref.WeakKeyDictionary()


def bind_metadata(metadata, engine):
    """Use `engine` for sessions without bind that access tables of `metadata`."""
    _metadata_binds[metadata] = engine


def _tables(mapper, clause):
    if mapper is not None:
        yield from inspect(mapper).tables
    if clause is not None:
        yield from find_tables(clause, check_columns=True, include_crud=True)


class MetadataBoundSession(Session):
    """Session that falls back to the engines registered with bind_metadata()."""

    def __init__(self, bind=None, **kw):
        kw.setdefault("autoflush", False)
        kw.setdefault("expire_on_commit", False)
        super().__init__(bind=bind, **kw)

    def get_bind(self, mapper=None, clause=None, **kw):
        try:
            return super().get_bind(mapper=mapper, clause=clause, **kw)
        except UnboundExecutionError:
            for table in _tables(mapper, clause):
                engine = _metadata_binds.get(table.metadata)
                if engine is not None:
                    return engine
            raise


class AutocommitSession(MetadataBoundSession):
    """Session committing each flush() and write statement outside begin()."""

    def __init__(self, bind=None, **kw):
        super().__init__(bind=bind, **kw)
        self._explicit_tx = None
        self._autocommitting = False

    def _in_explicit_tx(self):
        return self._explicit_tx is not None and self._explicit_tx.is_active

    def _autocommit(self):
        if self._autocommitting or self._in_explicit_tx() or not self.in_transaction():
            return
        self._autocommitting = True
        try:
            super().commit()
        finally:
            self._autocommitting = False

    def begin(self, *args, **kw):
        if args or kw:
            # Internal (SQLAlchemy 1.4 flush subtransaction) or nested begin.
            return super().begin(*args, **kw)
        if self.in_transaction() and not self._in_explicit_tx():
            # A previous read autobegan a transaction: make it the explicit one.
            self._explicit_tx = self.get_transaction()
        else:
            self._explicit_tx = super().begin(*args, **kw)
        return self._explicit_tx

    def flush(self, objects=None):
        super().flush(objects)
        self._autocommit()

    def release(self):
        """End the transaction left open by a read, so that the next one sees the current data."""
        if self._in_explicit_tx() or not self.in_transaction():
            return
        if self.new or self.dirty or self.deleted:
            # Waiting for a flush(), which commits.
            return
        try:
            self._autocommit()
        except DBAPIError:
            # Connection lost while idle: drop it, the next statement takes a new one.
            super().rollback()

    def execute(self, statement, *args, **kw):
        self.release()
        result = super().execute(statement, *args, **kw)
        # ORM results have no returns_rows: they always return rows.
        if not getattr(result, "returns_rows", True):
            self._autocommit()
        return result


def create_session(bind=None, autocommit=True, **kw):
    """Drop-in replacement for the SQLAlchemy 1.x sqlalchemy.orm.create_session()."""
    if autocommit:
        return AutocommitSession(bind=bind, **kw)
    return MetadataBoundSession(bind=bind, **kw)


class SharedSession(scoped_session):
    """A session kept for the life of the process: each thread works on its own one."""

    def release(self):
        self.registry().release()


def create_shared_session(bind=None, **kw):
    """create_session() for a session stored once and used by every thread of mmc-agent."""
    return SharedSession(lambda: AutocommitSession(bind=bind, **kw))
