<?php
/*
 * (c) 2004-2007 Linbox / Free&ALter Soft, http://linbox.com
 * (c) 2007-2008 Mandriva, http://www.mandriva.com
 *
 * $Id$
 *
 * This file is part of Mandriva Management Console (MMC).
 *
 * MMC is free software; you can redistribute it and/or modify
 * it under the terms of the GNU General Public License as published by
 * the Free Software Foundation; either version 2 of the License, or
 * (at your option) any later version.
 *
 * MMC is distributed in the hope that it will be useful,
 * but WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
 * GNU General Public License for more details.
 *
 * You should have received a copy of the GNU General Public License
 * along with MMC; if not, write to the Free Software
 * Foundation, Inc., 51 Franklin St, Fifth Floor, Boston, MA  02110-1301  USA
 */
?>
<?php

function existAclAttr($attr) {
    global $aclArray;
    if($aclArray)
    foreach ($aclArray as $items) {
        if (array_key_exists($attr,$items)) {
            return true;
        }
    }
    return false;
}

/**
 * return wich module correspond an attribute
 */
function getAclAttrModule($attr) {
    global $aclArray;
    foreach ($aclArray as $key=>$items) {
        if (array_key_exists($attr,$items)) {
            return $key;
        }
    }
    return false;
}

/**
 * Returns the current user ACL (access right) for the given attribute
 * @param $attr Attribute to get ACL for
 * @return '' (noright) or ro (read only) or rw (read/write)
 */
function getAclAttr($attr) {
    $ret = "";
    if ($_SESSION["login"]=="root") {
        $ret = "rw";
    }
    else {
        foreach ($_SESSION["aclattr"] as $key=>$val){
            $pos = strpos($key, $attr);
            if ($pos !== false && $pos == 0) {
                $ret = substr($key, -2, 2);
            }
        }
    }
    return $ret;
}

function hasCorrectAcl($module,$submod,$action) {
    global $noAclArray;
    if (isset($noAclArray[$module][$submod][$action]) &&
        ($noAclArray[$module][$submod][$action] == 1)) {
        return true;
    }
    if ($_SESSION["login"]=="root") {return true;}
    if (isset($_SESSION["acl"][$module][$submod][$action]["right"])) {return true;}
    return false;
}

function hasCorrectTabAcl($module, $submod, $action, $tab) {
    global $noAclTabArray;
    return (($_SESSION["login"] == "root")
            || (isset($noAclTabArray[join("/", array($module, $submod, $action, $tab))]))
            || (isset($_SESSION["acltab"][$module][$submod][$action][$tab]["right"])));
}

function hasCorrectModuleAcl($module, $checkRedir=true) {
  global $redirArray;
  /* if you are root */
  if ($_SESSION["login"]=="root") {return true;}
  /* if you have an ACL set for this module */
  if (isset($_SESSION["acl"][$module])) {return true;}
      /* FIXME: the next line may be wrong */
  if ($checkRedir && empty($redirArray[$module])) {return true;}
  return false;
}

function hasCorrectDashboardAcl($module, $page) {
  //Function use to check if the user has right for the specified widget page
  global $redirArray;
  $page .= "_dashboard";
  /* if you are root */
  if ($_SESSION["login"]=="root") {return true;}
  /* if you have an ACL set for this module */
  $submodules = array_keys($_SESSION["acl"][$module]);

  foreach($submodules as $submodule){
    if (isset($_SESSION["acl"][$module][$submodule][$page])) {return true;}
  }

  return false;
}

// True for root or a user whose profile applies on the root entity
function isRootEntityUser() {
  if (($_SESSION["login"] ?? '') == "root") {return true;}
  return ($_SESSION['glpi_user']['entities_id'] ?? null) === 0;
}

function getDefaultPage() {
    if ($_SESSION["login"] == "root") {
        $url = urlStrRedirect("base/main/default");
    }
    else if (hasCorrectAcl('dashboard', 'main', 'default')) {
        $url = urlStrRedirect("dashboard/main/default");
    }
    else {
        $MMCApp =& MMCApp::getInstance();
        # get first page in acl list which is not a popup
        if (isset($_SESSION["acl"])) {
            foreach($_SESSION["acl"] as $module => $modinfo) {
                foreach($modinfo as $submod => $submodinfo) {
                    foreach($submodinfo as $page => $pageinfo) {
                        # check page is not a popup
                        if (isset($MMCApp->_modules[$module]->_submod[$submod]->_pages[$page]) &&
                            $MMCApp->_modules[$module]->_submod[$submod]->_pages[$page]->_options['noHeader'] != 1 &&
                            $MMCApp->_modules[$module]->_submod[$submod]->_pages[$page]->_options['visible'] === true &&
                            $MMCApp->_modules[$module]->_submod[$submod]->_pages[$page]->_options['AJAX'] != true) {
                                # get url
                                $url = urlStrRedirect("$module/$submod/$page");
                                # stop foreach loops
                                break 3;
                        }
                    }
                }
            }
        }
    }

    if (!isset($url))
        return "index.php?error=".urlencode(_("You do not have required rights"));

    return $url;
}

?>
