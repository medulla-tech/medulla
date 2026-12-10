<?php
/*
 * (c) 2016-2020 Siveo, http://www.siveo.net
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
 * file : xmppmaster/consolexmpp.php
 */

require("modules/base/computers/localSidebar.php");
require("graph/navbar.inc.php");
require_once("modules/xmppmaster/includes/xmlrpc.php");

$safe = fn($v) => htmlspecialchars((string)$v, ENT_QUOTES | ENT_SUBSTITUTE, 'UTF-8');
$str  = fn($v) => is_string($v) ? $v : '';

$isCommandPost = isset($_POST['command']);
if ($isCommandPost) {
    verifyCSRFToken($_POST);
}

// Online relays: jid => hostname.
$relays = array();
$list = xmlrpc_getListPresenceRelay();
foreach (is_array($list) ? $list : array() as $relay) {
    if (is_array($relay) && $str($relay['jid'] ?? '') !== '') {
        $relays[$relay['jid']] = $str($relay['hostname'] ?? '') !== '' ? $relay['hostname'] : $relay['jid'];
    }
}

// Selected relay: the one just used, else the one given in the URL.
$machine = '';
$wanted = $isCommandPost ? $str($_POST['Machine'] ?? '') : $str($_GET['jid'] ?? '');
if (isset($relays[$wanted])) {
    $machine = $wanted;
} elseif ($wanted !== '') {
    foreach (array_keys($relays) as $jid) {
        if (strstr($jid . '/', '/', true) === strstr($wanted . '/', '/', true)) {
            $machine = (string)$jid;
            break;
        }
    }
}

$command = $str($_POST['command'] ?? '');

// A command is only sent to a relay of the list.
$uiduniq = '';
if ($isCommandPost && $machine !== '' && $machine === $wanted && trim($command) !== '') {
    $uiduniq = uniqid("shellcommande");
    $tabdata = array(
        "command" => $command,
        "machine" => $machine,
        "uidunique" => $uiduniq
    );
    xmlrpc_runXmppCommand("plugin_asynchromeremoteshell", $machine, array($tabdata));
}
$ran = ($uiduniq !== '');

if ($machine === '' && !empty($relays)) {
    $machine = (string)array_key_first($relays);
}
$relayName = ($machine !== '') ? $relays[$machine] : '';
$prompt = $relayName . '>';

$p = new PageGenerator(_T("Console Agent Relay Server", 'xmppmaster'));
$p->setSideMenu($sidemenu);
$p->display();

echo '<div class="xmpp-console" id="xmpp-console"'
   . ' data-uid="' . $safe($uiduniq) . '"'
   . ' data-running="' . $safe(_T("Command running...", "xmppmaster")) . '"'
   . ' data-code="' . $safe(_T("Return code: %s", "xmppmaster")) . '"'
   . ' data-empty="' . $safe(_T("No output", "xmppmaster")) . '"'
   . ' data-late="' . $safe(sprintf(
       _T("Sorry, the remote machine [%s] takes too much time to answer.", "xmppmaster"),
       $relayName
   )) . '">';

// Title bar: the relay the commands go to.
echo '<div class="xmpp-console-bar">';
echo '<label class="xmpp-console-relay-label" for="Machine">' . $safe(_T("Relays", "xmppmaster")) . '</label>';
echo '<select class="xmpp-console-relay" name="Machine" id="Machine" form="xmpp-console-form">';
foreach ($relays as $jid => $name) {
    printf(
        '<option value="%s"%s>%s</option>',
        $safe($jid),
        ((string)$jid === $machine) ? ' selected' : '',
        $safe($name)
    );
}
echo '</select>';
echo '</div>';

// Body: the command just sent, then its result once the relay has answered.
echo '<div class="xmpp-console-body" id="xmpp-console-body" tabindex="0">';
if ($ran) {
    echo '<div class="xmpp-console-line">'
       . '<span class="xmpp-console-prompt">' . $safe($prompt) . '</span>'
       . '<span class="xmpp-console-cmd">' . $safe($command) . '</span>'
       . '</div>';
}
echo '</div>';

// Hand-written form: the input line is part of the terminal, ValidatingForm would force a label/field table.
echo '<form method="post" id="xmpp-console-form" class="xmpp-console-form">';
echo '<input type="hidden" name="auth_token" value="' . $safe($_SESSION['auth_token'] ?? '') . '" />';
echo '<label class="xmpp-console-prompt" for="command" id="xmpp-console-prompt">' . $safe($prompt) . '</label>';
echo '<input type="text" class="xmpp-console-input" name="command" id="command"'
   . ' value="' . $safe($command) . '"'
   . ' aria-label="' . $safe(_T("Command", "xmppmaster")) . '"'
   . ' autocomplete="off" spellcheck="false" autocorrect="off" autocapitalize="off" autofocus />';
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
    var button = form.querySelector('input[name="bexec"]');
    var relay = document.getElementById('Machine');
    var promptLabel = document.getElementById('xmpp-console-prompt');
    var uid = root.getAttribute('data-uid');
    var pending = [];
    var clock = null;
    var running = null;

    function el(tag, cls, text) {
        var node = document.createElement(tag);
        node.className = cls;
        if (text !== undefined) {
            node.textContent = text;
        }
        return node;
    }

    function promptText() {
        var option = relay.options[relay.selectedIndex];
        return (option ? option.text : '') + '>';
    }

    // Spinner line, with the seconds elapsed since it was shown.
    function showRunning() {
        running = el('div', 'xmpp-console-running');
        running.setAttribute('role', 'status');
        var spinner = el('span', 'xmpp-console-spinner');
        spinner.setAttribute('aria-hidden', 'true');
        var elapsed = el('span', 'xmpp-console-elapsed', '0 s');
        running.appendChild(spinner);
        running.appendChild(el('span', 'xmpp-console-running-text', root.getAttribute('data-running')));
        running.appendChild(elapsed);
        body.appendChild(running);
        body.scrollTop = body.scrollHeight;
        var start = Date.now();
        clock = setInterval(function () {
            elapsed.textContent = Math.floor((Date.now() - start) / 1000) + ' s';
        }, 1000);
        root.classList.add('xmpp-console-busy');
        // readOnly, not disabled: the value must still be sent.
        command.readOnly = true;
    }

    function hideRunning() {
        if (clock) {
            clearInterval(clock);
            clock = null;
        }
        if (running && running.parentNode) {
            running.parentNode.removeChild(running);
        }
        running = null;
        root.classList.remove('xmpp-console-busy');
        command.readOnly = false;
        button.disabled = false;
        relay.disabled = false;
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

    relay.addEventListener('change', function () {
        promptLabel.textContent = promptText();
    });

    form.addEventListener('submit', function (e) {
        if (command.value.trim() === '' || relay.value === '' || root.classList.contains('xmpp-console-busy')) {
            e.preventDefault();
            return;
        }
        var line = el('div', 'xmpp-console-line');
        line.appendChild(el('span', 'xmpp-console-prompt', promptText()));
        line.appendChild(el('span', 'xmpp-console-cmd', command.value));
        body.appendChild(line);
        pending = [line];
        showRunning();
        // Deferred so the browser still sends the button name.
        setTimeout(function () {
            button.disabled = true;
        }, 0);
    });

    // Page restored from the back/forward cache.
    window.addEventListener('pageshow', function (e) {
        if (e.persisted && pending.length) {
            pending.forEach(function (node) {
                if (node.parentNode) {
                    node.parentNode.removeChild(node);
                }
            });
            pending = [];
            hideRunning();
        }
    });

    function status(text, error) {
        return el('div', 'xmpp-console-status' + (error ? ' xmpp-console-status-error' : ''), text);
    }

    function finish(nodes) {
        hideRunning();
        nodes.forEach(function (node) {
            body.appendChild(node);
        });
        body.scrollTop = body.scrollHeight;
        command.focus();
        command.select();
    }

    if (!uid) {
        command.focus();
        command.select();
        return;
    }

    // A command was just sent: ask for its result until it comes, or give up.
    var asked = Date.now();
    var giveUpAfter = 90000;
    showRunning();
    button.disabled = true;
    relay.disabled = true;

    function poll() {
        jQuery.ajax({
            url: 'modules/xmppmaster/xmppmaster/xmppremotecmdshell.php',
            data: {uidunique: uid},
            // Read as text: the script answers nothing at all until the result is there.
            dataType: 'text',
            cache: false
        }).always(function (answer, state) {
            var data = null;
            if (state === 'success') {
                try {
                    data = JSON.parse(answer);
                } catch (err) {
                    data = null;
                }
            }
            if (data && data.stop === true) {
                var nodes = [];
                var output = (data.result === undefined || data.result === null) ? '' : String(data.result);
                if (output.replace(/\s+$/, '') !== '') {
                    nodes.push(el('pre', 'xmpp-console-output', output.replace(/[\r\n]+$/, '')));
                } else {
                    nodes.push(status(root.getAttribute('data-empty'), false));
                }
                if (data.codereturn !== undefined && data.codereturn !== null) {
                    var code = String(data.codereturn);
                    nodes.push(status(root.getAttribute('data-code').split('%s').join(code), code !== '0'));
                }
                finish(nodes);
            } else if (Date.now() - asked >= giveUpAfter) {
                finish([status(root.getAttribute('data-late'), true)]);
            } else {
                setTimeout(poll, 3000);
            }
        });
    }
    setTimeout(poll, 2000);
})();
</script>
