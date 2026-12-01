-- SPDX-FileCopyrightText: 2024-2026 Medulla, http://www.medulla-tech.io
-- SPDX-License-Identifier: GPL-2.0-or-later
-- file : services/contrib/kiosk/sql/schema-010.sql
--
-- =======================================
-- Database kiosk
-- =======================================
-- Active Directory groups of the user logged on a machine.

USE `kiosk`;

START TRANSACTION;

CREATE TABLE IF NOT EXISTS `machine_adgroups` (
    `machine_id` INT NOT NULL COMMENT 'xmppmaster.machines.id',
    `adname` VARCHAR(255) NOT NULL,
    PRIMARY KEY (`machine_id`, `adname`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

UPDATE version SET Number = 10;

COMMIT;
