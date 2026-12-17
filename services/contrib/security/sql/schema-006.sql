START TRANSACTION;

-- Schema 006: index covering the reads of the CVE links, views prepared by the scan. Replayable.
-- The links of software_cves are read in mass: with the fix status and the targeted platforms in the index,
-- the rows are no longer read.

ALTER TABLE `software_cves`
    ADD INDEX IF NOT EXISTS `idx_glpi_software_cve_fix_target`
        (`glpi_software_name`, `software_version`, `cve_id`, `fix_available`, `target_platform`);

-- Views prepared by the scan (and by a change of the display policies, for the counters), read by the lists.
-- All four are rebuilt in one transaction; the policies they were prepared for are marked in `policies`
-- (category 'prepared'). Names are binary: matched as the lists do, neither case nor trailing spaces folded.
-- The exploited_* counters count the exploited CVEs only (their total is `exploited`).

CREATE TABLE IF NOT EXISTS `software_machines` (
    `glpi_software_name` varchar(255) COLLATE utf8mb4_nopad_bin NOT NULL COMMENT 'Software or OS name in GLPI',
    `software_version` varchar(255) COLLATE utf8mb4_nopad_bin NOT NULL,
    `machine_id` int(10) unsigned NOT NULL COMMENT 'GLPI id of the computer',
    `platform` varchar(10) NOT NULL COMMENT 'Of the machine: windows, linux, macos, empty if unknown',
    `software_name` varchar(255) COLLATE utf8mb4_nopad_bin NOT NULL COMMENT 'Name shown in the lists: source package of a Linux binary, else the name given by CVE Central',
    PRIMARY KEY (`glpi_software_name`, `software_version`, `machine_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='Which machine has which vulnerable software version, from the GLPI inventory';

CREATE TABLE IF NOT EXISTS `software_stats` (
    `software_name` varchar(255) COLLATE utf8mb4_nopad_bin NOT NULL COMMENT 'software_machines.software_name',
    `software_version` varchar(255) COLLATE utf8mb4_nopad_bin NOT NULL,
    `platform` varchar(10) NOT NULL COMMENT 'CVEs counted: the ones of the machines of this platform having it, empty for all its machines',
    `linux` tinyint(1) NOT NULL COMMENT 'Distribution package, displayed as its source package',
    `is_extension` tinyint(1) NOT NULL COMMENT 'Browser extension',
    `is_os` tinyint(1) NOT NULL COMMENT 'Windows system',
    `total_cves` int(10) unsigned NOT NULL,
    `critical` int(10) unsigned NOT NULL,
    `high` int(10) unsigned NOT NULL,
    `medium` int(10) unsigned NOT NULL,
    `low` int(10) unsigned NOT NULL,
    `exploited` int(10) unsigned NOT NULL,
    `max_cvss` decimal(3,1) NOT NULL,
    `exploited_critical` int(10) unsigned NOT NULL,
    `exploited_high` int(10) unsigned NOT NULL,
    `exploited_medium` int(10) unsigned NOT NULL,
    `exploited_low` int(10) unsigned NOT NULL,
    `exploited_max_cvss` decimal(3,1) NOT NULL,
    PRIMARY KEY (`software_name`, `software_version`, `platform`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='CVE counters of each displayed software version';

CREATE TABLE IF NOT EXISTS `machine_stats` (
    `machine_id` int(10) unsigned NOT NULL COMMENT 'GLPI id of the computer',
    `total_cves` int(10) unsigned NOT NULL,
    `critical` int(10) unsigned NOT NULL,
    `high` int(10) unsigned NOT NULL,
    `medium` int(10) unsigned NOT NULL,
    `low` int(10) unsigned NOT NULL,
    `exploited` int(10) unsigned NOT NULL,
    `max_cvss` decimal(3,1) NOT NULL,
    `exploited_critical` int(10) unsigned NOT NULL,
    `exploited_high` int(10) unsigned NOT NULL,
    `exploited_medium` int(10) unsigned NOT NULL,
    `exploited_low` int(10) unsigned NOT NULL,
    `exploited_max_cvss` decimal(3,1) NOT NULL,
    PRIMARY KEY (`machine_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='CVE counters of each machine';

CREATE TABLE IF NOT EXISTS `entity_cves` (
    `platform` varchar(10) NOT NULL COMMENT 'Machines counted: windows, linux, macos, empty for all',
    `entity_id` int(10) unsigned NOT NULL COMMENT 'GLPI id of the entity',
    `cve_id` int(11) NOT NULL COMMENT 'cves.id',
    `machines` int(10) unsigned NOT NULL COMMENT 'Machines of the entity having the CVE',
    PRIMARY KEY (`platform`, `entity_id`, `cve_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='Which entity is touched by which CVE; a machine has one entity, so machines add up';

UPDATE `version` SET `Number` = 6;

COMMIT;
