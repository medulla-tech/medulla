<?php
/*
 * (c) 2016-2018 Siveo, http://www.siveo.net
 *
 * $Id$
 *
 * This file is part of MMC, http://www.siveo.net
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
 * file : consolecomputerxmpp.php
 */

require("modules/base/computers/localSidebar.php");
require("graph/navbar.inc.php");
require_once("modules/xmppmaster/includes/xmlrpc.php");

require_once("modules/medulla_server/includes/utilities.php"); # for quickGet method
require_once("modules/dyngroup/includes/utilities.php");

$uninventoried = !empty($_GET['uninventoried']);
if (!$uninventoried) {
    include_once('modules/medulla_server/includes/menu_actionaudit.php');
}

$safe = fn($v) => htmlspecialchars((string)$v, ENT_QUOTES | ENT_SUBSTITUTE, 'UTF-8');
$str  = fn($v) => is_string($v) ? $v : '';

$isCommandPost = isset($_POST['command']);
if ($isCommandPost) {
    verifyCSRFToken($_POST);
}

// Bounded server side: anything outside 10-60 falls back to 10.
$timeout = filter_var(
    $_POST['timeout'] ?? null,
    FILTER_VALIDATE_INT,
    array('options' => array('min_range' => 10, 'max_range' => 60))
);
if ($timeout === false || $timeout === null) {
    $timeout = 10;
}

$uuid = $str($_GET['objectUUID'] ?? ($_POST['objectUUID'] ?? ''));
if (!$uninventoried) {
    $jid = $str($_GET['jid'] ?? ($_POST['jid'] ?? ''));
    $machine = isset($_POST['Machine'])
        ? $str($_POST['Machine'])
        : ($uuid != '' ? $str(xmlrpc_getjidMachinefromuuid($uuid)) : $jid);
    $info = ($machine !== '') ? xmlrpc_getMachinefromjid($machine) : array();
    if (!is_array($info)) {
        $info = array();
    }
    $platform = $str($info['platform'] ?? '');
    $hostname = $str($info['hostname'] ?? '');
} else {
    $info     = array();
    $machine  = $str($_GET['jid'] ?? '');
    $platform = $str($_GET['platform'] ?? '');
    $hostname = $str($_GET['hostname'] ?? '');
}
$displayName = ($hostname !== '') ? $hostname : $machine;

// Decorative prompt: the machine name, never a fake path or user.
$promptName = ($hostname !== '') ? $hostname : (string)strstr($machine . '@', '@', true);
$prompt = $promptName . '>';

$osIcon = '';
if ($platform !== '') {
    // Same rule as msc/ajaxPackageFilter.php.
    if (preg_match("#Microsoft#i", $platform)) {
        $osIcon = 'win';
    } elseif (preg_match("#macOS|darwin|Mac OS#i", $platform)) {
        $osIcon = 'mac';
    } else {
        $osIcon = 'linux';
    }
}

// Entity name: the user's own entity list first, else the name given by the machine list.
$entity = '';
if (isset($info['entity_id']) && is_scalar($info['entity_id']) && (string)$info['entity_id'] !== '') {
    $locations = getUserLocations();
    foreach (is_array($locations) ? $locations : array() as $loc) {
        if (is_array($loc) && ($loc['uuid'] ?? '') === 'UUID' . $info['entity_id']) {
            $entity = $str($loc['name'] ?? '');
            break;
        }
    }
}
if ($entity === '') {
    // The machine lists pass this value already HTML-encoded.
    $entity = trim(html_entity_decode(
        $str($_POST['entity'] ?? ($_GET['entity'] ?? '')),
        ENT_QUOTES | ENT_HTML5,
        'UTF-8'
    ));
}

$command = $str($_POST['command'] ?? '');

$ran       = false;
$hasResult = false;
$output    = '';
$exitCode  = null;
$errorText = '';

if ($isCommandPost && trim($machine) !== '' && trim($command) !== '') {
    $ran = true;
    $re = xmlrpc_remotecommandshell($command, $machine, $timeout);
    $ss = is_array($re) ? $re : json_decode((string)$re, true);

    if (!is_array($ss)) {
        $errorText = _T("No response from the machine.", "xmppmaster");
        new NotifyWidgetFailure($safe($errorText));
    } elseif (isset($ss['err'])) {
        if ($ss['err'] == 'Timeout Error') {
            $errorText = sprintf(
                _T("Sorry, the remote machine [%s] takes too much time to answer.", "xmppmaster"),
                $displayName
            );
        } else {
            $err = is_scalar($ss['err']) ? (string)$ss['err'] : json_encode($ss['err']);
            $errorText = sprintf(_T("Error : %s", "xmppmaster"), $err);
        }
        new NotifyWidgetFailure($safe($errorText));
    } else {
        $lines = $ss['result'] ?? array();
        if (is_array($lines)) {
            $output = implode('', array_map(fn($l) => is_scalar($l) ? (string)$l : '', $lines));
        } elseif (is_scalar($lines)) {
            $output = (string)$lines;
        }
        $output   = rtrim($output, "\r\n");
        $exitCode = (isset($ss['code']) && is_scalar($ss['code'])) ? (string)$ss['code'] : null;
        $hasResult = true;
    }
}

$p = new PageGenerator(_T("Console", 'xmppmaster') . ' ' . $safe($displayName));
$p->setSideMenu($sidemenu);
$p->display();

echo '<div class="xmpp-console" id="xmpp-console"'
   . ' data-prompt="' . $safe($prompt) . '"'
   . ' data-running="' . $safe(_T("Command running...", "xmppmaster")) . '">';

// Title bar: system logo, machine, platform, entity.
echo '<div class="xmpp-console-bar">';
if ($osIcon !== '') {
    echo '<img class="xmpp-console-os" src="img/os/' . $osIcon . '.svg" width="18" height="18"'
       . ' alt="' . $safe($platform) . '" title="' . $safe($platform) . '" />';
}
echo '<span class="xmpp-console-host">' . $safe($displayName) . '</span>';
if ($platform !== '') {
    echo '<span class="xmpp-console-platform">' . $safe($platform) . '</span>';
}
if ($entity !== '') {
    echo '<span class="xmpp-console-entity">'
       . '<span class="xmpp-console-entity-label">' . $safe(_T("Entity", "xmppmaster")) . '</span>'
       . '<span class="xmpp-console-entity-name">' . $safe($entity) . '</span>'
       . '</span>';
}
echo '</div>';

// Body: last command, its output, its status.
echo '<div class="xmpp-console-body" id="xmpp-console-body" tabindex="0">';
if ($ran) {
    echo '<div class="xmpp-console-line">'
       . '<span class="xmpp-console-prompt">' . $safe($prompt) . '</span>'
       . '<span class="xmpp-console-cmd">' . $safe($command) . '</span>'
       . '</div>';
    if ($hasResult) {
        if ($output !== '') {
            // The parser drops one newline right after <pre>: emit it ourselves.
            echo '<pre class="xmpp-console-output">' . "\n" . $safe($output) . '</pre>';
        } else {
            echo '<div class="xmpp-console-status">' . $safe(_T("No output", "xmppmaster")) . '</div>';
        }
        if ($exitCode !== null) {
            $statusClass = 'xmpp-console-status';
            if ($exitCode !== '0') {
                $statusClass .= ' xmpp-console-status-error';
            }
            echo '<div class="' . $statusClass . '">'
               . sprintf($safe(_T("Return code: %s", "xmppmaster")), $safe($exitCode))
               . '</div>';
        }
    } else {
        echo '<div class="xmpp-console-status xmpp-console-status-error">' . $safe($errorText) . '</div>';
    }
}
echo '</div>';

// Hand-written form: the input line is part of the terminal, ValidatingForm would force a label/field table.
echo '<form method="post" id="xmpp-console-form" class="xmpp-console-form">';
echo '<input type="hidden" name="auth_token" value="' . $safe($_SESSION['auth_token'] ?? '') . '" />';
echo '<input type="hidden" name="Machine" value="' . $safe($machine) . '" />';
if ($entity !== '') {
    echo '<input type="hidden" name="entity" value="' . $safe($entity) . '" />';
}
echo '<label class="xmpp-console-prompt" for="command">' . $safe($prompt) . '</label>';
echo '<input type="text" class="xmpp-console-input" name="command" id="command"'
   . ' value="' . $safe($command) . '"'
   . ' aria-label="' . $safe(_T("Command", "xmppmaster")) . '"'
   . ' autocomplete="off" spellcheck="false" autocorrect="off" autocapitalize="off" autofocus />';
echo '<span class="xmpp-console-timeout">'
   . '<label class="xmpp-console-timeout-label" for="timeout">' . $safe(_T("Time limit", "xmppmaster")) . '</label>'
   . '<input type="number" class="xmpp-console-timeout-input" name="timeout" id="timeout"'
   . ' value="' . $safe($timeout) . '" min="10" max="60" step="1"'
   . ' title="' . $safe(_T("Timeout (seconds)", "xmppmaster")) . '"'
   . ' aria-label="' . $safe(_T("Timeout (seconds)", "xmppmaster")) . '" />'
   . '<span class="xmpp-console-timeout-unit">s</span>'
   . '</span>';
echo '<input type="submit" class="xmpp-console-run" name="bexec" value="' . $safe(_T("Run", "xmppmaster")) . '" />';
echo '</form>';

echo '</div>';
?>
<script type="text/javascript">
(function () {
    var root = document.getElementById('xmpp-console');
    var body = document.getElementById('xmpp-console-body');
    var form = document.getElementById('xmpp-console-form');
    if (!root || !body || !form) {
        return;
    }
    var command = form.querySelector('input[name="command"]');
    var timeout = form.querySelector('input[name="timeout"]');
    var button = form.querySelector('input[name="bexec"]');
    var pending = [];
    var timer = null;

    function el(tag, cls, text) {
        var node = document.createElement(tag);
        node.className = cls;
        if (text !== undefined) {
            node.textContent = text;
        }
        return node;
    }

    function reset() {
        if (timer) {
            clearInterval(timer);
            timer = null;
        }
        pending.forEach(function (node) {
            if (node.parentNode) {
                node.parentNode.removeChild(node);
            }
        });
        pending = [];
        root.classList.remove('xmpp-console-busy');
        command.readOnly = false;
        button.disabled = false;
    }

    // The terminal ends just above the page footer, whatever the window size.
    function fit() {
        // Oversized first, to measure what the page layout keeps under the terminal.
        body.style.height = '3000px';
        var top = body.getBoundingClientRect().top + window.pageYOffset;
        var under = document.documentElement.scrollHeight - (body.getBoundingClientRect().bottom + window.pageYOffset);
        body.style.height = Math.max(140, Math.floor(window.innerHeight - top - under)) + 'px';
    }
    fit();
    // Again once the rest of the page (footer included) is laid out.
    window.addEventListener('load', fit);
    window.addEventListener('resize', fit);

    body.scrollTop = body.scrollHeight;
    command.focus();
    command.select();

    form.addEventListener('submit', function (e) {
        if (command.value.trim() === '' || root.classList.contains('xmpp-console-busy')) {
            e.preventDefault();
            return;
        }
        var total = parseInt(timeout.value, 10);
        if (isNaN(total) || total < 10 || total > 60) {
            total = 10;
        }
        var line = el('div', 'xmpp-console-line');
        line.appendChild(el('span', 'xmpp-console-prompt', root.getAttribute('data-prompt')));
        line.appendChild(el('span', 'xmpp-console-cmd', command.value));

        var running = el('div', 'xmpp-console-running');
        running.setAttribute('role', 'status');
        var spinner = el('span', 'xmpp-console-spinner');
        spinner.setAttribute('aria-hidden', 'true');
        var elapsed = el('span', 'xmpp-console-elapsed', '0 s / ' + total + ' s');
        running.appendChild(spinner);
        running.appendChild(el('span', 'xmpp-console-running-text', root.getAttribute('data-running')));
        running.appendChild(elapsed);

        body.appendChild(line);
        body.appendChild(running);
        pending = [line, running];
        body.scrollTop = body.scrollHeight;

        var start = Date.now();
        timer = setInterval(function () {
            elapsed.textContent = Math.floor((Date.now() - start) / 1000) + ' s / ' + total + ' s';
        }, 1000);

        root.classList.add('xmpp-console-busy');
        // readOnly, not disabled: the value must still be sent.
        command.readOnly = true;
        // Deferred so the browser still sends the button name.
        setTimeout(function () {
            button.disabled = true;
        }, 0);
    });

    // Page restored from the back/forward cache.
    window.addEventListener('pageshow', function (e) {
        if (e.persisted) {
            reset();
        }
    });
})();
</script>
