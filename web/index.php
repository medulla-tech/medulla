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
 * file: index.php
 */

ob_start();
session_name("PULSESESSION");
ini_set('session.cookie_httponly', 1);
ini_set('session.cookie_samesite', 'Lax');
if (!empty($_SERVER['HTTPS']) && $_SERVER['HTTPS'] !== 'off') {
    ini_set('session.cookie_secure', 1);
}
session_start();

if (isset($_SESSION['sessiontimeout']) || isset($_SESSION['expire'])) {
    session_unset();
    session_destroy();
}

// Only a locale shipped with the interface may be requested
$reqLang = $_POST['lang'] ?? $_GET['lang'] ?? null;
$reqLangValid = is_string($reqLang) && ($reqLang === 'C'
    || (preg_match('/^[A-Za-z_]+$/', $reqLang) && is_file(__DIR__ . "/modules/base/locale/$reqLang/LC_MESSAGES/base.mo")));
if ($reqLangValid) {
    $_SESSION['lang'] = $reqLang;
}

require_once "includes/utils.inc.php";
require_once "includes/config.inc.php";
require_once "modules/base/includes/users.inc.php";
require_once "modules/base/includes/edit.inc.php";
require_once "modules/base/includes/groups.inc.php";
require_once "includes/PageGenerator.php";

global $conf;
$error = "";
$login = "";
$safe = function ($value) {
    return htmlspecialchars((string)$value, ENT_QUOTES, 'UTF-8');
};

$servLabelList = array();
$servDescList = array();
foreach ($conf as $key => $value) {
    if (strstr((string)$key, "server_")) {
        $servDescList[] = $conf[$key]["description"];
        $servLabelList[] = (string)$key;
    }
}

// Organisation (o)
if (array_key_exists('o', $_GET)) {
    $o = preg_replace('/[^a-zA-Z0-9._\-]/', '', (string)$_GET['o']);
    $o = preg_replace('/\s+/', ' ', str_replace('-', ' ', $o));
    if ($o === '') unset($_SESSION['o']); else $_SESSION['o'] = $o;
} else {
    unset($_SESSION['o']);
}
$client = $_SESSION['o'] ?? 'MMC';

// Direct OIDC redirect - if provider parameter is set, redirect to OIDC authentication
if (isset($_GET['provider']) && !empty($_GET['provider'])) {
    $provider = preg_replace('/[^a-zA-Z0-9._-]/', '', (string)$_GET['provider']);
    // Verify provider exists for this client
    $providers = get_providers_list($client);
    $providerExists = false;
    foreach ($providers as $p) {
        if ($p['name'] === $provider) {
            $providerExists = true;
            break;
        }
    }
    if ($providerExists) {
        $_SESSION['selectedProvider'] = $provider;
        header("Location: providers.php");
        exit;
    }
    // If provider doesn't exist, continue to normal login page with error
    $error = sprintf(_("Provider '%s' not found"), htmlspecialchars($provider));
}

// Magic Link - Token
if (isset($_GET['token'])) {
    $token = (string)$_GET['token'];
    $login = magic_link_peek($token);

    // (re) Creation of a clean session
    // L'identifiant de session est genere par PHP (CSPRNG) et regenere
    // apres authentification dans includes/createSession.inc.php
    session_destroy();
    session_name("PULSESESSION");
    ini_set('session.cookie_httponly', 1);
    ini_set('session.cookie_samesite', 'Lax');
    if (!empty($_SERVER['HTTPS']) && $_SERVER['HTTPS'] !== 'off') {
        ini_set('session.cookie_secure', 1);
    }
    session_start();

    $_SESSION["timezone_offset"]                = $_POST["timezone_offset"] ?? "";
    $_SESSION["connection_local"]               = $_POST["connection_local"] ?? "";
    $_SESSION["connection_utc"]                 = $_POST["connection_utc"] ?? "";
    $_SESSION["connection_serveur_web_utc"]     = (new DateTime('now', new DateTimeZone('UTC')))->format('Y-m-d H:i:s');
    $_SESSION["connection_serveur_web_local"]   = date('Y-m-d H:i:s');
    $_SESSION["ip_addr"]                        = $_SERVER["REMOTE_ADDR"];

    $serverKey = $conf['global']['default_server'] ?? null;
    if (!$serverKey || empty($conf[$serverKey]['url'])) {
        foreach ($conf as $k => $v) {
            if ($k !== 'global' && is_array($v) && !empty($v['url'])) { $serverKey = $k; break; }
        }
    }
    if ($serverKey && !empty($conf[$serverKey]['url'])) {
        $_SESSION["XMLRPC_agent"]               = parse_url($conf[$serverKey]["url"]);
        $_SESSION["agent"]                      = $serverKey;
        $_SESSION["XMLRPC_server_description"]  = $conf[$serverKey]["description"] ?? $serverKey;
    }

    $_SESSION['o']           = $_SESSION['o'] ?? 'MMC';
    $_SESSION['login']       = (string)$login;
    $_SESSION['pass']        = '';
    $_SESSION['RPCSESSION']  = '';
    $_SESSION['AUTH_METHOD'] = 'magic';

    if ($login && validateToken($login, $token)) {
        include "includes/createSession.inc.php";
        $root = $conf['global']['root'] ?? '';
        header("Location: {$root}main.php");
        exit;
    }

    // Invalid/expired token
    header('Location: token.php?status=invalid');
    exit;
}

$providers = get_providers_list($client);

if (isset($_POST["bConnect"]) || isset($_POST["bMagicLink"])) {

    $login   = trim((string)($_POST["username"] ?? ''));
    $pass    = (string)($_POST["password"] ?? '');
    $isMagic = isset($_POST["bMagicLink"]) || ((int)($_POST["magic_link"] ?? 0) === 1);

    // Nouvelle session web
    // L'identifiant de session est genere par PHP (CSPRNG) et regenere
    // apres authentification dans includes/createSession.inc.php
    session_destroy();
    session_name("PULSESESSION");
    ini_set('session.cookie_httponly', 1);
    ini_set('session.cookie_samesite', 'Lax');
    if (!empty($_SERVER['HTTPS']) && $_SERVER['HTTPS'] !== 'off') {
        ini_set('session.cookie_secure', 1);
    }
    session_start();

    $_SESSION["timezone_offset"]                = $_POST["timezone_offset"] ?? "";
    $_SESSION["connection_local"]               = $_POST["connection_local"] ?? "";
    $_SESSION["connection_utc"]                 = $_POST["connection_utc"] ?? "";
    $_SESSION["connection_serveur_web_utc"]     = (new DateTime('now', new DateTimeZone('UTC')))->format('Y-m-d H:i:s');
    $_SESSION["connection_serveur_web_local"]   = date('Y-m-d H:i:s');
    $_SESSION["ip_addr"]                        = $_SERVER["REMOTE_ADDR"];

    $srvKey = is_string($_POST["server"] ?? null) ? $_POST["server"] : '';
    if (in_array($srvKey, $servLabelList, true)) {
        $_SESSION["XMLRPC_agent"]               = parse_url($conf[$srvKey]["url"]);
        $_SESSION["agent"]                      = $srvKey;
        $_SESSION["XMLRPC_server_description"]  = $conf[$srvKey]["description"];
    } else {
        $error = sprintf(_("The server %s does not exist"), $safe($srvKey));
    }

    $_SESSION['o'] = $client;

    // Connexion - Magic link
    if ($isMagic) {
        if ($login === '') {
            $error = _("Please enter your login to receive a magic link.");
        } elseif (!filter_var($login, FILTER_VALIDATE_EMAIL)) {
            $error = _("Please enter a valid email address to receive a magic link.");
        } else {
            // Sending the email then redirection to token.php
            include "includes/magiclink.inc.php";
            exit;
        }
    }
    // Connexion - Password
    else {
        if ($conf['global']['disable_root_login'] && $login === 'root') {
            $error = _("Login failed. The root user cannot log in through the web interface.");
        }
        elseif (empty($error) && auth_user($login, $pass)) {
            include "includes/createSession.inc.php";
            header("Location: main.php");
            exit;
        } else {
            if (!isXMLRPCError()) {
                $error = _("Login failed. Please make sure that you entered the right username and password. Both fields are case sensitive.");
            }
        }
    }

    // A failed attempt is shown after a redirect, so that reloading the page
    // does not send the form again.
    $_SESSION['login_flash'] = array('error' => $error, 'login' => $login);
    if ($reqLangValid) {
        $_SESSION['lang'] = $reqLang;
    }
    $back = "index.php";
    if (safeCount($servLabelList) > 1 && in_array($srvKey, $servLabelList, true)) {
        $back .= "?server=" . rawurlencode($srvKey);
    }
    header("Location: " . $back);
    exit;
}

if (isset($_SESSION['login_flash']) && is_array($_SESSION['login_flash'])) {
    $error = (string)($_SESSION['login_flash']['error'] ?? '');
    $login = (string)($_SESSION['login_flash']['login'] ?? '');
    unset($_SESSION['login_flash']);
}

if (!empty($_GET["error"]) && is_string($_GET["error"])) {
    $error = htmlspecialchars(urldecode($_GET["error"]), ENT_QUOTES, 'UTF-8') . "<br/>" . $error;
}
if (isset($_GET["agentsessionexpired"])) {
    $error = _("You have been logged out because the session between the MMC web interface and the MMC agent expired.");
}
if (isset($_GET["sessionexpired"])) {
    $error = _("Your session has expired due to inactivity. Please log in again.");
}
// Display flag only: the message is good news, not an error
$alertSuccess = false;
if (isset($_GET["signout"])) {
    $error = _("You have been successfully logged out.");
    $alertSuccess = true;
    $_SESSION = array();
    session_destroy();
}
if (isset($_GET["update"])) {
    if ($_GET["update"] === "success") {
        $error = _("Update successful. Please reconnect.");
        $alertSuccess = true;
    } elseif ($_GET["update"] === "fail") {
        $error = _("Error updating. You have been disconnected for security reasons.");
        $alertSuccess = false;
    }
    $_SESSION = array();
    session_destroy();
}

// Language of the rendered texts, for the lang attribute of the page
$htmlLang = defined('LC_MESSAGES') ? str_replace('_', '-', (string)strtok((string)setlocale(LC_MESSAGES, 0), '.@')) : '';
if (in_array($htmlLang, array('', 'C', 'POSIX'), true)) {
    $htmlLang = 'en';
}
?>

<!DOCTYPE html>
<html lang="<?= $safe($htmlLang) ?>">

<head>
    <title>Medulla / Management Console</title>
    <meta http-equiv="Content-Type" content="text/html; charset=utf-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1" />
    <link href="graph/css/login.css" rel="stylesheet" media="screen" type="text/css" />
    <link rel="icon" href="img/common/favicon.ico" />
    <script src="jsframework/lib/jquery-3.2.1.min.js" type="text/javascript"></script>
    <script src="jsframework/lib/jquery-ui-1.12.1/jquery-ui.min.js" type="text/javascript"></script>
</head>

<body>

    <main id="loginBox">
        <div id="header">
            <img src="img/logo/medulla.svg" alt="Medulla" />
        </div>
        <div id="interface">
            <div id="content">

                <?php
                // Notifications are never printed as HTML here: plain text in a
                // standard alert box is shown escaped, anything else (XML-RPC
                // error box, traceback) becomes one generic line.
                $notices = array();
                $technical = false;
                if (isset($_SESSION['notify']) && is_array($_SESSION['notify'])) {
                    foreach ($_SESSION['notify'] as $n) {
                        $n = unserialize($n);
                        if (!($n instanceof NotifyWidget)) {
                            continue;
                        }
                        foreach ((array)$n->strings as $s) {
                            if (is_string($s) && preg_match('#^<div class="alert[a-z -]*">([^<]+)</div>$#', $s, $m) && trim($m[1]) !== '') {
                                $notices[] = htmlspecialchars(trim($m[1]), ENT_QUOTES, 'UTF-8', false);
                            } else {
                                $technical = true;
                            }
                        }
                        $n->flush();
                    }
                }
                unset($_SESSION['notify']);
                if ($technical) {
                    $notices[] = $safe(_("Unable to log in at the moment. Please contact your administrator."));
                }
                foreach (array_unique($notices) as $notice) {
                    $error .= ($error ? '<br/>' : '') . $notice;
                }
                $alertSuccess = $alertSuccess && !$notices;
                if ($error && $alertSuccess) {
                    echo '<div id="alert" class="is-success" role="status">' . stripslashes($error) . '</div>';
                } elseif ($error) {
                    echo '<div id="alert" role="alert">' . stripslashes($error) . '</div>';
                }
                ?>
                <div id="login">
                    <!--Login content -->

                    <form class="form-inline" action="index.php" method="post" name="loginForm" id="loginForm">
                        <!-- Champ caché pour le décalage horaire -->
                        <input type="hidden" id="timezone_offset" name="timezone_offset">
                        <input type="hidden" id="connection_local" name="connection_local">
                        <input type="hidden" id="connection_utc" name="connection_utc">
                        <?php

                        $reqServer = $_GET['server'] ?? null;
                        if (is_string($reqServer) && in_array($reqServer, $servLabelList, true)) {
                            $selectedServer = $reqServer;
                        } else {
                            $selectedServer = $servLabelList[0] ?? '';
                        }
                        // SelectItem escapes neither values nor labels
                        $servList = new SelectItem("server", "changeServerLang");
                        $servList->setElements(array_map(function ($desc) {
                            return htmlspecialchars((string)$desc, ENT_QUOTES, 'UTF-8', false);
                        }, $servDescList));
                        $servList->setElementsVal(array_map($safe, $servLabelList));
                        $servList->setSelected($safe($selectedServer));

                        $langLabelList = array();
                        $langDescList = array();
                        $languages = list_system_locales(realpath("modules/base/locale/"));
                        $langDesc = getArrLocale();
                        foreach ($languages as $value) {
                            if (!empty($langDesc[$value])) {
                                $langDescList[] = $langDesc[$value];
                            } else {
                                $langDescList[] = $safe($value);
                            }
                            $langLabelList[] = $safe($value);
                        }
                        $langList = new SelectItem("lang", "changeServerLang");
                        $langList->setElements($langDescList);
                        $langList->setElementsVal($langLabelList);

                        $reqLang = $_GET['lang'] ?? null;
                        if (!is_string($reqLang) || !in_array($reqLang, $languages, true)) {
                            // Get browser lang
                            $acceptLanguageHeader = $_SERVER['HTTP_ACCEPT_LANGUAGE'] ?? '';
                            $lang_1 = substr($acceptLanguageHeader, 0, 2);
                            $lang_2 = str_replace('-', '_', substr($acceptLanguageHeader, 0, 5));

                            // If lang1 = en => LANG =  C
                            if ($lang_1 == 'en') {
                                $_SESSION['lang'] = 'C';
                            } elseif // We check other languages
                            // Searching with xx_XX pattern
                            (in_array($lang_2, $languages)) {
                                $_SESSION['lang'] = $lang_2;
                            } else {
                                // Searching with xx pattern
                                foreach ($languages as $lang) {
                                    if (substr($lang, 0, 2) == $lang_1) {
                                        $_SESSION['lang'] = $lang;
                                    }
                                }
                            }
                        }

                        if (isset($_SESSION['lang']) && in_array($_SESSION['lang'], $languages, true)) {
                            $selectedLang = $_SESSION['lang'];
                        } else {
                            $selectedLang = html_entity_decode((string)($langDescList[0] ?? ''), ENT_QUOTES, 'UTF-8');
                        }
                        $langList->setSelected($safe($selectedLang));

                        if (safeCount($servDescList) == 1) {
                            printf('<input type="hidden" id="server" name="server" value="%s" />', $safe($servLabelList[0]));
                        } else {
                        ?>
                            <div class="control-group">
                                <label class="control-label" for="server"><?php echo  _("Server"); ?></label>
                                <div class="controls select-control">
                                    <?php $servList->display(); ?>
                                </div>
                            </div>
                        <?php } ?>
                        <div class="control-group">
                            <label class="control-label" for="username"><?php echo  _("Login"); ?></label>
                            <div class="controls">
                                <input name="username" type="text" class="input-small" id="username" value="<?= htmlspecialchars($login, ENT_QUOTES, 'UTF-8') ?>" autocomplete="username" autocapitalize="none" spellcheck="false" autofocus />
                            </div>
                        </div>
                        <?php if (!$conf['global']['magic_link']): ?>
                        <div class="control-group">
                            <label class="control-label" for="password"><?= _("Password"); ?></label>
                            <div class="controls">
                                <input name="password" type="password" class="input-small" id="password" value="" autocomplete="current-password" />
                            </div>
                        </div>
                        <?php endif; ?>
                        <script type="text/javascript">
                            function changeServerLang() {
                                window.location = "index.php?server=" + encodeURIComponent(jQuery('#server').val()) + "&lang=" + encodeURIComponent(jQuery('#lang').val());
                            }
                        </script>
                        <div class="control-group login-submit">
                            <div class="controls">
                                <?php if ($conf['global']['magic_link']): ?>
                                    <input name="bMagicLink" type="submit" class="btn btn-primary" id="magic_link_button" value="<?= _("Send Magic Link"); ?>" />
                                    <input type="hidden" name="magic_link" value="1">
                                    <?php else: ?>
                                    <input name="bConnect" type="submit" class="btn btn-primary" id="connect_button" value="<?= _("Connect"); ?>" />
                                    <input type="hidden" name="magic_link" value="0">
                                <?php endif; ?>
                            </div>
                        </div>
                    </form>

                    <?php if (!empty($providers)): ?>
                        <form action="providers.php" method="post" id="loginFormProvider">
                            <div class="control-group provider-group">
                                <div class="divider"><span><?= _("or"); ?></span></div>

                                <?php foreach ($providers as $row):
                                    $providerSafe = htmlspecialchars($row['name'], ENT_QUOTES, 'UTF-8');
                                    $logoUrl = htmlspecialchars($row['logo_url'] ?: './img/login/oidc.png', ENT_QUOTES, 'UTF-8');
                                ?>
                                    <button class="login-btn provider-btn" type="submit" name="selectedProvider" value="<?= $providerSafe ?>">
                                        <img src="<?= $logoUrl ?>" alt="">
                                        <span><?= sprintf(_("Sign in with %s"), $providerSafe) ?></span>
                                    </button>
                                <?php endforeach; ?>

                                <input type="hidden" name="lang" value="<?= htmlspecialchars($_SESSION['lang'] ?? 'fr', ENT_QUOTES, 'UTF-8') ?>">
                                <input type="hidden" name="o"    value="<?= htmlspecialchars($client, ENT_QUOTES, 'UTF-8') ?>">
                            </div>
                        </form>
                    <?php endif; ?>
                </div> <!-- login -->
            </div> <!-- content -->
        </div> <!-- interface -->

        <!-- Posted with loginForm through its form attribute -->
        <div class="login-lang">
            <label for="lang"><?= _("Language") ?></label>
            <select class="mmc-select" name="lang" id="lang" form="loginForm" onchange="changeServerLang(); return false;">
                <?php $langList->displayContent(); ?>
            </select>
        </div>
    </main>
    <?php
    if (isCommunityVersion() && is_file("license.php")) {
        require("license.php");
    }
    if ($conf["global"]["demo"]) {
        require("demobanner.php");
    }
    if ($error && !$alertSuccess) {
        print '<script type="text/javascript">$("#alert").effect("shake");</script>';
    }
    ?>

    <script type="text/javascript">
        // One-time messages leave the address: a reload shows a clean page
        (function() {
            if (!window.history.replaceState || typeof URL !== 'function') {
                return;
            }
            var url = new URL(window.location.href);
            ['signout', 'sessionexpired', 'agentsessionexpired', 'update', 'error'].forEach(function(name) {
                url.searchParams.delete(name);
            });
            window.history.replaceState(null, '', url.pathname + url.search);
        })();

        function NOW(offset) {

            var date = new Date();
            var aaaa = date.getUTCFullYear();
            var gg = date.getUTCDate();
            var mm = (date.getUTCMonth() + 1);
            if (gg < 10)
                gg = "0" + gg;
            if (mm < 10)
                mm = "0" + mm;
            var cur_day = aaaa + "-" + mm + "-" + gg;
            var hours = date.getUTCHours() - offset
            var minutes = date.getUTCMinutes()
            var seconds = date.getUTCSeconds();
            if (hours < 10)
                hours = "0" + hours;
            if (minutes < 10)
                minutes = "0" + minutes;
            if (seconds < 10)
                seconds = "0" + seconds;
            return cur_day + " " + hours + ":" + minutes + ":" + seconds;
        }

        jQuery(document).ready(function() {
            // detect the time difference compared to UTC
            const offset = -new Date().getTimezoneOffset() / 60;
            // Insert the jet lag in the hidden field
            jQuery('#timezone_offset').val(offset);
            // Get the present time locally
            jQuery('#connection_local').val(NOW(-offset));
            // get the current time in UTC
            jQuery('#connection_utc').val(NOW(0));

        });
    </script>
</body>

</html>
<?php
ob_end_flush();
?>
