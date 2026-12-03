-- =============================================================
-- Création des tables de configuration des plugins pour Medulla
--
-- Contexte :
-- Centralisation des paramètres de configuration dynamiques liés à GLPI.
-- Cette table remplace le fichier de configuration glpi.ini.local.
--
-- Qui ?
-- - Administrateurs / techniciens : gestion des paramètres via le module admin.
-- - Applications / services Medulla : lecture des paramètres de configuration.
--
-- Où ?
-- - Base de données 'admin'.
--
-- Quoi ?
-- - Stocke les paramètres de configuration sous forme structurée :
--   section, nom, type, valeur, valeur par défaut et description.
--
-- Règles :
-- - Unicité du couple (section, nom) afin d'éviter les doublons.
-- - Le paramètre est actif par défaut (`activer = TRUE`).
-- - Le type par défaut est `string`.
-- - La description est obligatoire pour documenter l’usage du paramètre.
-- =============================================================

START TRANSACTION;

USE admin;

UPDATE version SET Number = 7;

COMMIT;
