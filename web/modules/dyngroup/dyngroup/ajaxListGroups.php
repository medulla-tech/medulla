<?php
/*
 * (c) 2004-2007 Linbox / Free&ALter Soft, http://linbox.com
 * (c) 2007 Mandriva, http://www.mandriva.com
 * (c) 2016-2023 Siveo, http://www.siveo.net
 * (c) 2024-2025 Medulla, http://www.medulla-tech.io
 *
 * $Id$
 *
 * This file is part of MMC, http://www.medulla-tech.io
 *
 * MMC is free software; you can redistribute it and/or modify
 * it under the terms of the GNU General Public License as published by
 * the Free Software Foundation; either version 3 of the License, or
 * any later version.
 *
 * MMC is distributed in the hope that it will be useful,
 * but WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
 * GNU General Public License for more details.
 *
 * You should have received a copy of the GNU General Public License
 * along with MMC; If not, see <http://www.gnu.org/licenses/>.
 * file: ajaxListGroups.php
 */

require_once('modules/glpi/includes/xmlrpc.php');
require_once('modules/imaging/includes/xmlrpc.inc.php');
require("modules/medulla_server/includes/profiles_xmlrpc.inc.php");
require_once("modules/medulla_server/includes/utilities.php");
require_once("includes/UIComponents.php");

global $conf;
$maxperpage = $conf["global"]["maxperpage"];

$start = 0;
if (isset($_GET["start"])) {
    $start = $_GET['start'];
}

if(isset($_GET['type'])) {
    $is_gp = $_GET['type'];
} else {
    $is_gp = 0;
}

$params = array('min'=>$start, 'max'=>$start + $maxperpage, 'filter'=>$_GET["filter"]);

if (isset($_GET['favourite'])) {
    $params['canShow'] = true;
    $params['localSidebar'] = true;
}

if ($is_gp == 1) { # Profile
    $list = getAllProfiles($params);
    $count = countAllProfiles($params);
} else {
    $list = getAllGroups($params);
    $count = countAllGroups($params);

    $ownerlist = [];
    // on recuperer les id des possedeurs du groupes
    foreach ($list as $group) {
        if (isset($group->owner_login) && !in_array($group->owner_login, $ownerlist, true)) {
            $ownerlist[] = $group->owner_login;
        }
    }
    $entitiesByUser = getLocationsForUsersName($ownerlist);
}
$filter = $_GET["filter"];

// Empty state handling
if ($count == 0) {
    if (isset($_GET['favourite'])) {
        EmptyStateBox::show(
            _T("No favourite groups", "dyngroup"),
            _T("Mark groups as favourite to see them here.", "dyngroup")
        );
    } elseif ($is_gp == 1) {
        EmptyStateBox::show(
            _T("No imaging groups", "dyngroup"),
            _T("Create an imaging group to get started.", "dyngroup")
        );
    } else {
        EmptyStateBox::show(
            _T("No groups", "dyngroup"),
            _T("Create a group to get started.", "dyngroup")
        );
    }
    return;
}

$ids  = array();
$name = array();
$type = array();
$show = array();
$owner = array();

$actionxmppquickdeploy = array();
$action_delete = array();
$array_action_owner = array(); // on veut display le group avec le droit du posseseur de group

if ($is_gp != 1) { // Simple Group
    $delete = new ActionPopupItem(_T("Delete this group", 'dyngroup'), "delete_group", "delete", "id", "base", "computers", null, 400);
} else { // Imaging group
    $delete = new ActionPopupItem(_T("Delete this imaging group", 'dyngroup'), "delete_group", "delete", "id", "imaging", "manage", null, 400);
}

if (in_array("xmppmaster", $_SESSION["supportModList"])) {
    $DeployQuickxmpp = new ActionPopupItem(_("Quick action"), "deployquickgroup", "quick", "computer", "xmppmaster", "xmppmaster");
    $DeployQuickxmpp->setWidth(600);
}

/**
 * Création d'une action "Display this group's content as the owner"
 * -----------------------------------------------------------------
 * @param string $desc        Description de l'action (affichée en tooltip)
 * @param string $action      Nom de l'action appelée dans l'URL (ici "display")
 * @param string $classCss    Classe CSS pour le <li> du lien (ex: "displaygroup")
 * @param string $paramString Nom du paramètre GET principal qui sera ajouté à l'URL (ici "login")
 * @param string $module      Module de l'application (ici "base")
 * @param string $submod      Sous-module de l'application (ici "computers")
 * @param string $tab         (optionnel) Nom de l'onglet, ajouté dans l'URL si non null
 * @param mixed  $mod         (optionnel) Indicateur de contexte "mod", ajouté par défaut si présent
 * @param array  $staticParams (optionnel) Tableau clé/valeur de paramètres GET statiques,
 *                             toujours ajoutés dans l'URL en plus du paramètre principal
 *
 * Exemple :
 *   - Ici on définit "login=root" comme paramètre principal (avec display())
 *   - On ajoute aussi des paramètres fixes : "restreint=1&entity=1"
 */
$action_display_group_owner = new ActionItem(
    _T("Display this group's content as the owner", 'dyngroup'),
    "display",       // action
    "displaygroup",  // classe CSS
    "login",         // paramètre GET principal
    "base",          // module
    "computers",     // sous-module
    null,            // pas d'onglet
    false,           // pas de mod
    array(           // paramètres GET statiques ajoutés systématiquement
        'restreint' => 1,
        'entity'    => 1
    )
);

$empty = new EmptyActionItem();

$owner = $name = $type = $show = $ids = [];
$array_action_owner = [];
$actionxmppquickdeploy = [];
$action_delete = [];
$checkboxes = [];

$bulkBar = new BulkSelectBar(
    urlStrRedirect("base/computers/delete_group"),
    $is_gp,
    'group-select',
    [
        'confirmDeleteOne'  => _T("Delete this group?", "dyngroup"),
        'confirmDeleteMany' => _T("Delete %d groups?", "dyngroup"),
        'partialErrors'     => _T("Some groups could not be deleted:", "dyngroup"),
    ]
);

$convergenceCounts = [];
if (in_array("dyngroup", $_SESSION["supportModList"] ?? [])
    && function_exists('xmlrpc_get_active_convergence_counts')) {
    $pageGids = [];
    foreach ($list as $group) {
        $pageGids[] = (string)$group->id;
    }
    if (!empty($pageGids)) {
        $result = xmlrpc_get_active_convergence_counts($pageGids);
        if (is_array($result)) {
            $convergenceCounts = $result;
        }
    }
}

foreach ($list as $group) {
    // Nettoyage des infos propriétaire
    $owneruser   = clean_xss($group->owner_login ?? '');
    $owneruserid = clean_xss($group->owner_id ?? '');
    $owner[]     = $owneruser; // stocke le propriétaire

    // Prépare les infos de base du groupe
    $groupData = [
        "id"        => clean_xss($group->id),
        "gid"       => clean_xss($group->id),
        "groupname" => clean_xss($group->name),
        "type"      => clean_xss($is_gp),
        "owner"     => $owneruser,
        "idowner"   => $owneruserid,
        "exist"     => clean_xss($group->exists ?? 0),
        "is_owner"  => clean_xss($group->is_owner ?? 0),
        "login"     => ($owneruser !== '' ? $owneruser : ($_SESSION['login'] ?? ''))
    ];

    if (!empty($owneruser) && isset($entitiesByUser[$owneruser][0])) {
        $entityInfo = $entitiesByUser[$owneruser][0];
        $groupData['entity_id']             = clean_xss($entityInfo['entity_id']);
        $groupData['entity_name']           = clean_xss($entityInfo['entity_name']);
        $groupData['entity_completename']   = $entityInfo['entity_completename'];
        $groupData['profile']               = clean_xss($entityInfo['profile']);
        $groupData['is_recursive']          = clean_xss($entityInfo['is_recursive']);
        $groupData['is_dynamic']            = clean_xss($entityInfo['is_dynamic']);
    }

    // Cas particulier : groupe particulier avec profil "gp"
    if ($is_gp == 1) {
        $profile = xmlrpc_getProfileLocation($group->id);
        $groupData['profile'] = clean_xss($profile);
    }

    // Ajoute dans la liste finale
    $ids[] = $groupData;

    // Stockage des autres infos pour affichage
    $name[] = clean_xss($group->getName());

    // Type dynamique ou statique
    if ($group->isDyn()) {
        $type[] = (!$group->isRequest()
            ? sprintf(_T('result (%s)', 'dyngroup'), $group->countResult())
            : _T('query', 'dyngroup'));
    } else {
        $type[] = _T('static group', 'dyngroup');
    }

    $show[] = ($group->canShow() ? _T('Yes', 'dyngroup') : _T('No', 'dyngroup'));


    // Suppression possible ?
    if ($groupData['is_owner'] == "1" || $_SESSION['login'] == "root") {
        $action_delete[] = $delete;
        $nbConvergences = (int)($convergenceCounts[(string)$group->id] ?? 0);
        if ($nbConvergences == 1) {
            $convergenceNote = _T("with 1 convergence", "dyngroup");
        } elseif ($nbConvergences > 1) {
            $convergenceNote = sprintf(_T("with %d convergences", "dyngroup"), $nbConvergences);
        } else {
            $convergenceNote = '';
        }
        $bulkBar->addItem(clean_xss($group->id), clean_xss($group->name), $convergenceNote);
    } else {
        $action_delete[] = $empty;
        $bulkBar->addEmpty();
    }

    // Déploiement rapide XMPP
    if (in_array("xmppmaster", $_SESSION["supportModList"])) {
        $actionxmppquickdeploy[] = $DeployQuickxmpp;
    }
}

$ids_grp = [];
foreach($ids as $index => $gid_grp) {
    $ids_grp[] = 'g_'.$gid_grp['groupname'];
}

if ($is_gp != 1) { // Simple Group
    $n = new OptimizedListInfos($name, _T('Group name', 'dyngroup'));
} else { // Imaging group
    $n = new OptimizedListInfos($name, _T('Group name', 'dyngroup'));
}

$n->setCssIds($ids_grp);
$n->setParamInfo($ids);

$n->setTableHeaderPadding(0);
$n->setItemCount($count);
$n->setNavBar(new AjaxNavBar($count, $filter));
$n->start = 0;
$n->end   = $conf["global"]["maxperpage"];

if (($_SESSION['login'] ?? '') === "root") {
    $n->addExtraInfo($owner, _T('Owner', 'dyngroup'));
}
if ($is_gp != 1) {
    $n->addExtraInfo($type, _T('Type', 'dyngroup'));
}
$n->addExtraInfo($show, _T('Favourite', 'dyngroup'));
if ($is_gp != 1) { // Simple group
    $n->addActionItem(new ActionItem(
        _T("Display this group's content", 'dyngroup'),
        "display", "displaygroup", "id", "base", "computers"
    ));
} else {
    $n->addActionItem(new ActionItem(
        _T("Display this imaging group's content", 'dyngroup'),
        "display", "displaygroup", "id", "imaging", "manage"
    ));
}

if ($is_gp != 1) { // Simple group
    if (in_array("inventory", $_SESSION["supportModList"] ?? [])) {
        $n->addActionItem(new ActionItem(_T("Inventory on this group", "dyngroup"),
            "groupinvtabs", "inventory", "inventory", "base", "computers"));
    }
    $n->addActionItem(new ActionItem(_T("Edit this group", 'dyngroup'),
        "computersgroupedit", "edit", "id", "base", "computers"));
    $n->addActionItem(new ActionItem(_T("Share this group", 'dyngroup'),
        "edit_share", "groupshare", "id", "base", "computers"));

    if (in_array("msc", $_SESSION["supportModList"] ?? [])) {
        if (!in_array("xmppmaster", $_SESSION["supportModList"] ?? [])) {
            $n->addActionItem(new ActionItem(_T("Read log", "dyngroup"),
                "groupmsctabs", "logfile", "computer", "base", "computers", "grouptablogs"));
        }
        $n->addActionItem(new ActionItem(_T("Software deployment on this group", "dyngroup"),
            "groupmsctabs", "install", "computer", "base", "computers"));
    }
    if (in_array("update", $_SESSION["supportModList"] ?? [])) {
        $n->addActionItem(new ActionItem(_T("Update on this group", "dyngroup"),
            "view_updates", "reload", "id", "base", "computers"));
    }
    $n->addActionItem(new ActionItem(_("Deploy specific update on this group"),
        "deployWinGroup", "updateone", "updates", "updates", "updates"));
    $upgradeGroup = new ActionPopupItem(_T("Upgrade this group", "dyngroup"),
        "upgradeWinGroup", "up", "updates", "updates", "updates", null, 500);
    if (in_array("updates", $_SESSION["modulesList"] ?? [])) {
        require_once("modules/updates/includes/html.inc.php");
        if (!updatesUpgradeGroupAllowed()) {
            $upgradeGroup = new EmptyActionItem(_T("Upgrade this group", "dyngroup"));
            $upgradeGroup->setClassCss("up");
        }
    }
    $n->addActionItem($upgradeGroup);
} else { // Imaging group
    if (in_array("inventory", $_SESSION["supportModList"] ?? [])) {
        $n->addActionItem(new ActionItem(_T("Inventory on this imaging group", "dyngroup"),
            "groupinvtabs", "inventory", "inventory", "imaging", "manage"));
    }
    $n->addActionItem(new ActionItem(_T("Edit this imaging group", 'dyngroup'),
        "computersgroupedit", "edit", "id", "imaging", "manage"));
    $n->addActionItem(new ActionItem(_T("Share this imaging group", 'dyngroup'),
        "edit_share", "groupshare", "id", "imaging", "manage"));
    if (in_array("msc", $_SESSION["supportModList"] ?? [])) {
        if (!in_array("xmppmaster", $_SESSION["supportModList"] ?? [])) {
            $n->addActionItem(new ActionItem(_T("Read log", "dyngroup"),
                "groupmsctabs", "logfile", "computer", "imaging", "manage", "grouptablogs"));
        }
        $n->addActionItem(new ActionItem(_T("Software deployment on this imaging group", "dyngroup"),
            "groupmsctabs", "install", "computer", "imaging", "manage"));
    }
    if (in_array("imaging", $_SESSION["supportModList"] ?? [])) {
        if (xmlrpc_isImagingInProfilePossible()) {
            $n->addActionItem(new ActionItem(_("Imaging management"),
                "groupimgtabs", "imaging", "computer", "imaging", "manage"));
        }
    }
}

if (in_array("xmppmaster", $_SESSION["supportModList"] ?? [])) {
    $n->addActionItemArray($actionxmppquickdeploy);
}

$n->addActionItemArray($action_delete);
if (in_array("glpi", $_SESSION["modulesList"])) {
    // Custom inventory export (choose the inventory sections)
    $n->addActionItem(new ActionPopupItem(_T("Csv export", "dyngroup"),
        "inventory_export", "csv", "computer", "base", "computers", null, 600));
}

$n->display();

$bulkBar->display();