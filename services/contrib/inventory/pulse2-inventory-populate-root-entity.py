#!/usr/bin/python3
# -*- coding: utf-8 -*-
# SPDX-FileCopyrightText: 2008 Mandriva, http://www.mandriva.com/
# SPDX-FileCopyrightText: 2018-2023 Siveo <support@siveo.net>
# SPDX-License-Identifier: GPL-3.0-or-later

import sys

try:
    from sqlalchemy import create_engine, MetaData, Table, select, and_, __version__
except ImportError:
    print("SqlAlchemy was not found, please install it !")
    sys.exit(1)


def usage(argv):
    print(f"Usage: {argv[0]} db_conn_string [--id entity_id|--name entity_name]")
    print(
        "Where db_conn_string is a SQLAlchemy connection string, e.g. mysql://user:password@host/database",
    )
    return 1


if __name__ == "__main__":
    if len(sys.argv) not in [2, 4]:
        sys.exit(usage(sys.argv))

    if tuple(int(x) for x in __version__.split(".")[:2]) < (1, 4):
        print("Wrong version of SqlAlchemy found, please install version 1.4 or later !")
        sys.exit(1)

    get_entity = False
    if len(sys.argv) == 4:
        if sys.argv[2] == "--id":
            id_entity = sys.argv[3]
            get_entity = True
        elif sys.argv[2] == "--name":
            id_entity = -1
            name_entity = sys.argv[3]
            get_entity = True
        else:
            print(f"dont know this option : {sys.argv[2]}")
            sys.exit(1)

    mysql_db = create_engine(sys.argv[1])
    metadata = MetaData()

    inventory = Table("Inventory", metadata, autoload_with=mysql_db)
    machine = Table("Machine", metadata, autoload_with=mysql_db)
    entity = Table("Entity", metadata, autoload_with=mysql_db)
    hasentity = Table("hasEntity", metadata, autoload_with=mysql_db)
    hashardware = Table("hasHardware", metadata, autoload_with=mysql_db)

    with mysql_db.begin() as connection:
        computers = connection.execute(
            select(inventory.c.id, machine.c.id).where(
                and_(
                    machine.c.id == hashardware.c.machine,
                    hashardware.c.inventory == inventory.c.id,
                    inventory.c.Last == 1,
                )
            )
        ).fetchall()

        entity_id = 1
        if get_entity:
            if id_entity != -1:
                condition = entity.c.id == id_entity
            else:
                condition = entity.c.Label == name_entity
            ent = connection.execute(select(entity.c.id).where(condition)).fetchall()
            if ent is None or len(ent) == 0:
                print("Cant get the required entity")
                sys.exit(1)
            entity_id = ent[0][0]

        into_hasentity = [
            {"machine": computer[1], "entity": entity_id, "inventory": computer[0]}
            for computer in computers
        ]
        if into_hasentity:
            connection.execute(hasentity.insert(), into_hasentity)
