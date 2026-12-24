/*
 * (c) 2026 Medulla, http://www.medulla-tech.io
 *
 * This file is part of MMC, http://www.medulla-tech.io
 *
 * Remote control (modules/msc/msc/remote_control.php): protocol choice popup of the console,
 * then the window. Each part runs only where its root element is.
 */

// Protocol choice popup; run again each time the popup is filled
(function () {
    'use strict';

    var root = document.querySelector('.remote-popup[data-remote-control]');
    if (!root || !window.jQuery) {
        return;
    }
    var popup = jQuery(root);
    var remoteControl = JSON.parse(root.getAttribute('data-remote-control'));

    // The popup was placed before its style sheet was read
    var sheet = root.previousElementSibling;
    if (sheet && sheet.tagName === 'LINK' && !sheet.sheet) {
        sheet.addEventListener('load', function () {
            if (typeof window._defaultPlacement === 'function') {
                window._defaultPlacement();
            }
        });
    }

    // Address of the remote control window; pending: its waiting page, no session yet;
    // approval: the user of the computer is asked first
    function remotePage(type, pending, approval) {
        var params = { objectUUID: remoteControl.uuid, cn: remoteControl.cn, cux_type: type };
        if (pending) {
            params.pending = 1;
        }
        if (approval && type === 'VNC') {
            params.approval = 1;
        }
        if (type === 'RDP' && remoteControl.windows === false) {
            params.windows = 0;
        }
        var page = 'main.php?module=base&submod=computers&action=vnc_client&vnctype=remote&' + jQuery.param(params);
        return new URL(page, window.location.href).href;
    }

    // Swaps the tiles and the approval question, which keeps the height of the tiles
    function remoteAsk(show) {
        if (show) {
            popup.find('.remote-ask').css('min-height', popup.find('.remote-items').outerHeight());
        }
        popup.toggleClass('is-asking', show);
        if (show) {
            popup.find('.remote-ask .btnPrimary').trigger('focus');
        }
    }

    function endPending() {
        popup.removeClass('is-pending');
        popup.find('.remote-pending').prop('hidden', true);
    }

    // The wait is shown in the popup only (global: false keeps the page mask off),
    // so it looks the same from the computer list and from the inventory page
    function remoteConnect(win, type, cuxId, approval) {
        jQuery.ajax({
            type: "POST",
            url: "modules/xmppmaster/xmppmaster/actionreversesshguacamole.php",
            data: { uuid: remoteControl.uuid, cn: remoteControl.cn, cux_id: cuxId, cux_type: type, auth_token: remoteControl.authToken },
            dataType: "text",
            global: false
        })
        .done(function (text) {
            // The status closes the reply, whatever PHP may have written before it
            if (!/\{"status":"(ready|timeout)"\}\s*$/.test(text)) {
                win.close();
                alert(remoteControl.failed);
                return;
            }
            win.opener = null;
            win.location.replace(remotePage(type, false, approval));
        })
        .fail(function () {
            win.close();
            alert(remoteControl.failed);
        })
        .always(endPending);
    }

    function remoteOpen(type, askPermission) {
        if (popup.hasClass('is-pending')) {
            return;
        }
        // Windows VNC: the question first, the session opens on its answer
        if (type === 'VNC' && askPermission === undefined && popup.find('.remote-ask').length) {
            remoteAsk(true);
            return;
        }
        // Opened on the click: after the request the browser would block it
        // Connection number: for the relay request only, the window goes by the protocol
        var cuxId = remoteControl.connections[type];
        var win = window.open(remotePage(type, true), '_blank', 'width=1280,height=800');
        if (!win) {
            alert(remoteControl.blocked, "", "modal-info");
            return;
        }

        popup.addClass('is-pending');
        popup.find('.remote-pending').prop('hidden', false);

        if (askPermission === undefined) {
            remoteConnect(win, type, cuxId);
            return;
        }
        // The approval setting goes first: without it, no session is opened
        var refuse = function () {
            win.close();
            alert(remoteControl.failed);
            endPending();
        };
        jQuery.ajax({
            type: "POST",
            url: "modules/xmppmaster/xmppmaster/actionvncchangeperms.php",
            data: { action: "deployquick", objectUUID: remoteControl.uuid, cn: remoteControl.cn, askpermission: askPermission ? 1 : 0, auth_token: remoteControl.authToken },
            dataType: "text",
            global: false
        })
        .done(function (text) {
            if (/access denied|jid missing/.test(text) || !/"askpermission":"[01]"/.test(text)) {
                refuse();
                return;
            }
            remoteConnect(win, type, cuxId, askPermission);
        })
        .fail(refuse);
    }

    jQuery.each(remoteControl.connections, function (type) {
        popup.find('#' + type.toLowerCase()).on('click', function () {
            remoteOpen(type);
        });
    });

    popup.find('.remote-ask [data-askpermission]').on('click', function () {
        remoteOpen('VNC', jQuery(this).attr('data-askpermission') === '1');
        remoteAsk(false);
    });
    popup.find('.remote-ask-back').on('click', function () {
        remoteAsk(false);
    });
    // On the document: taken off first, the popup may be filled several times
    jQuery(document).off('keydown.remoteAsk').on('keydown.remoteAsk', function (event) {
        if (event.key === 'Escape' && jQuery('.remote-popup.is-asking:not(.is-pending)').length) {
            jQuery('.remote-popup').removeClass('is-asking');
        }
    });
})();

// Remote control window
(function () {
    'use strict';

    var config = window.remoteControlConfig;
    var stage = document.getElementById('remote-control-stage');
    if (!config || !stage) {
        return;
    }
    var statusBox = document.getElementById('remote-control-status');
    var statusSpinner = document.getElementById('remote-control-spinner');
    var statusMessage = document.getElementById('remote-control-message');
    var retryButton = document.getElementById('remote-control-retry');
    var stateBox = document.getElementById('remote-control-state');
    var stateText = document.getElementById('remote-control-state-text');
    var actionsBox = document.getElementById('remote-control-actions');
    var credentialsForm = document.getElementById('remote-control-credentials');
    var credentialsFields = document.getElementById('remote-control-fields');
    var clipboardHint = document.getElementById('remote-control-clipboard');
    var messages = config.messages;
    var fieldLabels = config.fields;

    // Guacamole status codes that have a sentence of their own
    var errorMessages = {
        0x0201: messages.busy,
        0x0202: messages.unreachable,
        0x0203: messages.closed,
        0x0205: messages.conflict,
        0x0207: messages.unreachable,
        0x0208: messages.unreachable,
        0x0209: messages.conflict,
        0x020A: messages.inactive,
        0x0301: messages.refused,
        0x0303: messages.refused,
        0x0308: messages.inactive,
        0x031D: messages.busy
    };

    var tunnel = new Guacamole.HTTPTunnel(config.tunnel);
    var guac = new Guacamole.Client(tunnel);
    var display = guac.getDisplay();
    var screenElement = display.getElement();
    var keyboard = new Guacamole.Keyboard(document);
    var mouse = new Guacamole.Mouse(screenElement);
    var ended = false;
    var sessionUp = false;
    var resizeTimer = null;
    var keepAlive = null;

    // Screens of the computer: the active one in the centre, the others as thumbnails on its right
    var screens = [];
    var activeScreen = 0;
    var thumbs = [];
    var thumbPixels = 360;
    var thumbTimer = null;
    var moveTimer = null;
    var viewport = null;
    var thumbColumn = null;

    // Real layout of the screens, asked to the server; config.screens holds it for the image size it was read at.
    // An answer that comes before the first image size is kept for it
    var layoutBusy = false;
    var layoutAgain = false;
    var layoutTimer = null;
    var layoutChanges = 0;
    var imageWidth = 0;
    var imageHeight = 0;

    // VNC: the screen stays hidden until the first layout request ends, at most this long once connected
    var layoutDelay = 3000;
    var layoutWait = config.protocol === 'VNC' && !!window.fetch;
    var revealTimer = null;

    // Clipboard, text only: never logged, never stored
    var clipboardLimit = 262144;
    var capturing = false;
    var lastSent = null;
    var lastReceived = null;
    var clipboardAuto = false;
    var clipboardManual = false;
    var pasteKey = null;
    var pasteKeyUp = false;
    var pasteTimer = null;

    // On a Mac, Cmd+C, Cmd+V and Cmd+X reach the computer as Ctrl+C, Ctrl+V and Ctrl+X
    var mac = /^mac/i.test(navigator.platform);
    var pasteChord = false;
    var metaKey = null;
    var metaSent = false;
    var metaUsed = false;
    var skippedKeyUp = null;

    // VNC opens in observation: mouse, keyboard and clipboard go to the computer only once the control is taken
    var watchable = config.protocol === 'VNC';
    var control = !watchable;
    var modeBusy = false;
    var endSent = false;
    var noticeTimer = null;
    var modeButton = document.getElementById('remote-control-mode');
    var modeLabel = document.getElementById('remote-control-mode-label');
    var ctrlAltDelButton = document.querySelector('.remote-control-action[data-action="ctrlaltdel"]');
    var authToken = config.authToken;
    delete config.authToken;

    // Stays hidden under the credentials form
    function showStatus(text, final) {
        window.clearTimeout(noticeTimer);
        statusMessage.textContent = text;
        statusSpinner.hidden = final;
        retryButton.hidden = !final;
        statusBox.hidden = !credentialsForm.hidden;
    }

    function hideStatus() {
        window.clearTimeout(noticeTimer);
        statusBox.hidden = true;
    }

    // Short message over the screen, which goes away by itself
    function showNotice(text) {
        showStatus(text, true);
        retryButton.hidden = true;
        noticeTimer = window.setTimeout(function () {
            if (!ended) {
                hideStatus();
            }
        }, 4000);
    }

    // Toolbar state; the actions exist only while the session is up
    function setState(name, text) {
        stateBox.setAttribute('data-state', name);
        stateText.textContent = text;
        actionsBox.hidden = name !== 'connected';
        showClipboardHint();
    }

    // Shown only when the local clipboard cannot be read without the paste shortcut
    function showClipboardHint() {
        clipboardHint.hidden = !clipboardManual || !control || stateBox.getAttribute('data-state') !== 'connected';
    }

    // Toolbar of a VNC session: state, button and Ctrl+Alt+Del follow the mode
    function showMode() {
        if (!watchable) {
            return;
        }
        stateBox.setAttribute('data-mode', control ? 'control' : 'observe');
        modeLabel.textContent = control ? messages.releaseControl : messages.takeControl;
        if (ctrlAltDelButton) {
            ctrlAltDelButton.hidden = !control;
        }
    }

    function modeUrl() {
        var url = new URL(window.location.href);
        url.searchParams.set('mode', '1');
        url.hash = '';
        return url.toString();
    }

    function modeBody(mode) {
        return new URLSearchParams({mode: mode, auth_token: authToken});
    }

    // The input follows the mode only once its token left in the tunnel; a refusal changes nothing
    function switchMode() {
        if (!watchable || modeBusy || ended || !sessionUp || !window.fetch) {
            return;
        }
        var wanted = !control;
        var refused = function () {
            if (!ended) {
                showNotice(messages.modeRefused);
            }
        };
        modeBusy = true;
        modeButton.disabled = true;
        fetch(modeUrl(), {
            method: 'POST',
            credentials: 'same-origin',
            cache: 'no-store',
            body: modeBody(wanted ? 'control' : 'observe')
        }).then(function (response) {
            if (!response.ok) {
                throw new Error('mode');
            }
            return response.json();
        }).then(function (data) {
            if (ended) {
                return;
            }
            // No token: the computer would stay in observation, so it is a refusal
            if (!data || data.granted !== true || typeof data.token !== 'string' || !data.token) {
                refused();
                return;
            }
            if (!wanted) {
                // Held keys are released while the computer still takes them
                metaUsed = true;
                keyboard.reset();
            }
            tunnel.sendMessage('medulla-mode', data.token);
            control = wanted;
            showMode();
            showSession();
        }).catch(refused).then(function () {
            modeBusy = false;
            modeButton.disabled = false;
        });
    }

    // Told once to the server, by a request that outlives the window; never for a session that did not start
    function sendEnd() {
        if (!watchable || !sessionUp || endSent) {
            return;
        }
        endSent = true;
        try {
            if (navigator.sendBeacon && navigator.sendBeacon(modeUrl(), modeBody('end'))) {
                return;
            }
            fetch(modeUrl(), {method: 'POST', credentials: 'same-origin', keepalive: true, body: modeBody('end')})
                .catch(function () {});
        } catch (error) {
            // Left to the server, which ends the session with its tunnel
        }
    }

    function sendClipboard(text) {
        if (!capturing || ended || typeof text !== 'string' || !text
            || text === lastSent || text === lastReceived || text.length > clipboardLimit) {
            return;
        }
        // Encoded here: Guacamole.StringWriter breaks the characters outside the basic plane
        var data = new TextEncoder().encode(text);
        if (data.length > clipboardLimit) {
            return;
        }
        var writer = new Guacamole.ArrayBufferWriter(guac.createClipboardStream('text/plain'));
        writer.sendData(data);
        writer.sendEnd();
        lastSent = text;
        lastReceived = null;
    }

    function readClipboard() {
        if (!clipboardAuto || !capturing || !document.hasFocus()) {
            return;
        }
        try {
            navigator.clipboard.readText().then(sendClipboard, function () {});
        } catch (error) {
            // Left to the paste shortcut
        }
    }

    function writeClipboard(text) {
        try {
            navigator.clipboard.writeText(text).then(null, function () {});
        } catch (error) {
            // No clipboard access in this browser
        }
    }

    // The V of a paste shortcut waits for the local text to leave first
    function releasePasteKey(send) {
        window.clearTimeout(pasteTimer);
        if (pasteKey !== null && send) {
            if (pasteChord) {
                sendCtrlChord(pasteKey);
            } else {
                guac.sendKeyEvent(1, pasteKey);
                if (pasteKeyUp) {
                    guac.sendKeyEvent(0, pasteKey);
                }
            }
        }
        pasteKey = null;
        pasteKeyUp = false;
        pasteChord = false;
    }

    function holdPasteKey(keysym, chord) {
        pasteKey = keysym;
        pasteChord = chord;
        pasteTimer = window.setTimeout(function () {
            releasePasteKey(true);
        }, 150);
    }

    // Pressed and released at once: the browser of a Mac gives no key up while Cmd is down
    function sendCtrlChord(keysym) {
        guac.sendKeyEvent(1, 0xFFE3);
        guac.sendKeyEvent(1, keysym);
        guac.sendKeyEvent(0, keysym);
        guac.sendKeyEvent(0, 0xFFE3);
    }

    function isPasteKey(keysym) {
        return keysym === 0x76 || keysym === 0x56;
    }

    function isClipboardKey(keysym) {
        return isPasteKey(keysym) || keysym === 0x63 || keysym === 0x43 || keysym === 0x78 || keysym === 0x58;
    }

    // The keyboard goes to the computer only while the session is up
    function captureKeyboard(active) {
        capturing = active;
        if (active) {
            keyboard.onkeydown = function (keysym) {
                var modifiers = keyboard.modifiers;
                releasePasteKey(true);
                skippedKeyUp = null;
                if (mac && (keysym === 0xFFE7 || keysym === 0xFFE8)) {
                    // Cmd is held back until the next key tells what it is for
                    metaKey = keysym;
                    metaSent = false;
                    metaUsed = false;
                    return false;
                }
                if (metaKey !== null) {
                    if (isClipboardKey(keysym) && !modifiers.alt && !modifiers.ctrl) {
                        if (metaSent) {
                            guac.sendKeyEvent(0, metaKey);
                            metaSent = false;
                        }
                        metaUsed = true;
                        if (isPasteKey(keysym)) {
                            holdPasteKey(keysym, true);
                            return true;
                        }
                        sendCtrlChord(keysym);
                        skippedKeyUp = keysym;
                        return false;
                    }
                    if (!metaSent) {
                        guac.sendKeyEvent(1, metaKey);
                        metaSent = true;
                    }
                } else if (!mac && isPasteKey(keysym) && modifiers.ctrl && !modifiers.alt) {
                    // Not cancelled, so that the browser raises its paste event
                    holdPasteKey(keysym, false);
                    return true;
                }
                guac.sendKeyEvent(1, keysym);
                return false;
            };
            keyboard.onkeyup = function (keysym) {
                if (keysym === pasteKey) {
                    pasteKeyUp = true;
                    return;
                }
                releasePasteKey(true);
                if (keysym === skippedKeyUp) {
                    skippedKeyUp = null;
                    return;
                }
                if (keysym === metaKey) {
                    if (metaSent) {
                        guac.sendKeyEvent(0, keysym);
                    } else if (!metaUsed) {
                        guac.sendKeyEvent(1, keysym);
                        guac.sendKeyEvent(0, keysym);
                    }
                    metaKey = null;
                    metaSent = false;
                    return;
                }
                guac.sendKeyEvent(0, keysym);
            };
        } else {
            releasePasteKey(false);
            metaUsed = true;
            keyboard.reset();
            metaKey = null;
            skippedKeyUp = null;
            keyboard.onkeydown = null;
            keyboard.onkeyup = null;
        }
    }

    // Toolbar and keyboard follow the session, the credentials form goes first
    function showSession() {
        if (!credentialsForm.hidden) {
            hideStatus();
            captureKeyboard(false);
            setState('required', messages.required);
        } else if (sessionUp && !layoutWait) {
            hideStatus();
            setState('connected', !watchable ? messages.connected : control ? messages.control : messages.observation);
            captureKeyboard(control);
            readClipboard();
        } else {
            showStatus(messages.waiting, false);
            setState('connecting', messages.waiting);
        }
    }

    // One field per parameter asked by the computer; the password is never kept
    function askCredentials(parameters) {
        if (ended || !parameters || !parameters.length) {
            return;
        }
        credentialsFields.textContent = '';
        var order = ['username', 'password', 'domain'];
        parameters.slice().sort(function (a, b) {
            return (order.indexOf(a) + 1 || order.length + 1) - (order.indexOf(b) + 1 || order.length + 1);
        }).forEach(function (name, index) {
            var field = document.createElement('div');
            var label = document.createElement('label');
            var input = document.createElement('input');
            field.className = 'remote-control-field';
            label.className = 'remote-control-label';
            label.htmlFor = 'remote-control-field-' + index;
            label.textContent = Object.prototype.hasOwnProperty.call(fieldLabels, name) ? fieldLabels[name] : name;
            input.className = 'remote-control-input';
            input.id = label.htmlFor;
            input.type = name === 'password' ? 'password' : 'text';
            input.name = name;
            input.autocomplete = 'off';
            input.spellcheck = false;
            input.setAttribute('autocapitalize', 'off');
            // No domain outside Windows: not shown, sent empty with the others
            if (name === 'domain' && config.windows === false) {
                input.type = 'hidden';
                credentialsFields.appendChild(input);
                return;
            }
            field.appendChild(label);
            field.appendChild(input);
            credentialsFields.appendChild(field);
        });
        var first = credentialsFields.querySelector('input:not([type="hidden"])');
        if (!first) {
            sendCredentials();
            return;
        }
        credentialsForm.hidden = false;
        showSession();
        first.focus();
    }

    function sendCredentials() {
        Array.prototype.forEach.call(credentialsFields.querySelectorAll('input'), function (input) {
            var stream = guac.createArgumentValueStream('text/plain', input.name);
            var writer = new Guacamole.StringWriter(stream);
            writer.sendText(input.value);
            writer.sendEnd();
        });
        closeCredentials();
        if (!ended) {
            showSession();
        }
    }

    function closeCredentials() {
        credentialsForm.hidden = true;
        credentialsFields.textContent = '';
    }

    // The first end wins: an error is not replaced by "Disconnected"
    function end(text) {
        if (ended) {
            return;
        }
        ended = true;
        sendEnd();
        if (keepAlive) {
            keepAlive.terminate();
            keepAlive = null;
        }
        window.clearTimeout(revealTimer);
        layoutWait = false;
        closeCredentials();
        captureKeyboard(false);
        watchThumbs();
        // The actions bar goes away with the session, and the way out of full screen with it
        if (document.fullscreenElement) {
            document.exitFullscreen().catch(function () {});
        }
        setState('disconnected', messages.disconnected);
        showStatus(text, true);
    }

    function fail(status) {
        var code = status && status.code;
        if (window.console) {
            console.warn('Remote control error', code, status && status.message);
        }
        var text = errorMessages[code] || messages.failed;
        // Approval asked and no image yet: a refusal and no answer end the same way
        if (config.approval && text === messages.unreachable && !imageWidth && !imageHeight) {
            text = messages.approval;
        }
        end(text);
    }

    // Rectangles of the screens in the remote image, from left to right
    function screensOf(width, height) {
        var listed = Array.isArray(config.screens) ? config.screens : [];
        var valid = listed.length > 0 && listed.every(function (screen) {
            return screen && [screen.x, screen.y, screen.width, screen.height].every(Number.isInteger)
                && screen.x >= 0 && screen.y >= 0 && screen.width > 0 && screen.height > 0
                && screen.x + screen.width <= width && screen.y + screen.height <= height;
        });
        if (valid) {
            return listed.map(function (screen) {
                return {x: screen.x, y: screen.y, width: screen.width, height: screen.height};
            }).sort(function (a, b) {
                return a.x - b.x || a.y - b.y;
            });
        }
        // VNC sends one image for all the screens: equal screens side by side, of a usual shape
        var count = 1;
        if (config.protocol === 'VNC') {
            var shapes = [16 / 9, 16 / 10, 4 / 3, 5 / 4, 21 / 9, 3 / 2];
            var closest = 0.02;
            for (var n = 1; n <= 4; n++) {
                if (width % n !== 0) {
                    continue;
                }
                var shape = width / n / height;
                var gap = Math.min.apply(null, shapes.map(function (usual) {
                    return Math.abs(shape - usual) / usual;
                }));
                if (gap < closest - 1e-9) {
                    closest = gap;
                    count = n;
                }
            }
        }
        var found = [];
        for (var i = 0; i < count; i++) {
            found.push({x: i * width / count, y: 0, width: width / count, height: height});
        }
        return found;
    }

    function createThumb(screen, index) {
        var thumb = document.createElement('button');
        var canvas = document.createElement('canvas');
        var number = document.createElement('span');
        thumb.type = 'button';
        thumb.className = 'remote-control-thumb';
        thumb.setAttribute('aria-label', messages.screen.replace('%s', index + 1));
        canvas.className = 'remote-control-thumb-image';
        canvas.width = thumbPixels;
        canvas.height = Math.round(thumbPixels * screen.height / screen.width);
        number.className = 'remote-control-thumb-number';
        number.setAttribute('aria-hidden', 'true');
        number.textContent = index + 1;
        thumb.appendChild(canvas);
        thumb.appendChild(number);
        thumb.addEventListener('click', function () {
            thumb.blur();
            selectScreen(index);
        });
        return thumb;
    }

    // Copied from the canvas of the display: the remote pointer is not part of it
    function drawThumbs() {
        var source = display.getDefaultLayer().getCanvas();
        if (document.hidden || !sessionUp || ended || !source.width || !source.height) {
            return;
        }
        thumbs.forEach(function (thumb, index) {
            if (index === activeScreen) {
                return;
            }
            var canvas = thumb.firstChild;
            var screen = screens[index];
            canvas.getContext('2d').drawImage(source, screen.x, screen.y, screen.width, screen.height,
                0, 0, canvas.width, canvas.height);
        });
    }

    // Thumbnails refreshed only while the session is up and has several screens
    function watchThumbs() {
        var wanted = sessionUp && !ended && screens.length > 1;
        if (wanted && thumbTimer === null) {
            thumbTimer = window.setInterval(drawThumbs, 500);
        } else if (!wanted && thumbTimer !== null) {
            window.clearInterval(thumbTimer);
            thumbTimer = null;
        }
    }

    // The screen shown in the centre has no thumbnail
    function hideActiveThumb() {
        thumbs.forEach(function (thumb, index) {
            thumb.hidden = index === activeScreen;
        });
    }

    function selectScreen(index) {
        if (index === activeScreen || !screens[index]) {
            return;
        }
        activeScreen = index;
        screenElement.classList.add('remote-control-screen-moving');
        window.clearTimeout(moveTimer);
        moveTimer = window.setTimeout(function () {
            screenElement.classList.remove('remote-control-screen-moving');
        }, 200);
        hideActiveThumb();
        fit();
        drawThumbs();
    }

    function showScreens() {
        [screenElement, viewport, thumbColumn].forEach(function (element) {
            if (element) {
                element.hidden = layoutWait;
            }
        });
    }

    // First layout request over, or waited long enough: the screen shows as it is laid out now
    function revealScreens() {
        if (!layoutWait) {
            return;
        }
        window.clearTimeout(revealTimer);
        layoutWait = false;
        showScreens();
        if (sessionUp) {
            showSession();
            fit();
            drawThumbs();
        }
    }

    // The display goes in a clipping box when the computer has several screens, and back
    function setScreens() {
        var found = screensOf(display.getWidth(), display.getHeight());
        if (found.length !== screens.length) {
            activeScreen = 0;
        }
        screens = found;
        thumbs.forEach(function (thumb) {
            if (thumb.parentNode) {
                thumb.parentNode.removeChild(thumb);
            }
        });
        thumbs = [];
        if (screens.length > 1) {
            if (!viewport) {
                viewport = document.createElement('div');
                viewport.className = 'remote-control-viewport';
                thumbColumn = document.createElement('div');
                thumbColumn.className = 'remote-control-thumbs';
            }
            if (screenElement.parentNode !== viewport) {
                stage.appendChild(viewport);
                stage.appendChild(thumbColumn);
                viewport.appendChild(screenElement);
                stage.classList.add('remote-control-stage-screens');
            }
            thumbs = screens.map(createThumb);
            thumbs.forEach(function (thumb) {
                thumbColumn.appendChild(thumb);
            });
            hideActiveThumb();
        } else if (viewport && screenElement.parentNode === viewport) {
            stage.appendChild(screenElement);
            stage.removeChild(viewport);
            stage.removeChild(thumbColumn);
            stage.classList.remove('remote-control-stage-screens', 'remote-control-stage-narrow');
            stage.style.removeProperty('--remote-control-thumb-size');
            screenElement.style.left = '';
            screenElement.style.top = '';
        }
        showScreens();
        watchThumbs();
        fit();
        drawThumbs();
    }

    // One request at a time; a failure or an empty list leaves the guessed screens in place
    function askScreens() {
        window.clearTimeout(layoutTimer);
        layoutTimer = null;
        if (config.protocol !== 'VNC' || ended || !window.fetch) {
            return;
        }
        if (layoutBusy) {
            layoutAgain = true;
            return;
        }
        var changes = layoutChanges;
        var url = new URL(window.location.href);
        var abort = window.AbortController ? new AbortController() : null;
        var abortTimer = window.setTimeout(function () {
            if (abort) {
                abort.abort();
            }
        }, 60000);
        url.searchParams.set('screens', '1');
        url.hash = '';
        layoutBusy = true;
        fetch(url.toString(), {
            credentials: 'same-origin',
            cache: 'no-store',
            signal: abort ? abort.signal : undefined
        }).then(function (response) {
            if (!response.ok) {
                throw new Error('layout');
            }
            return response.json();
        }).then(function (data) {
            var listed = data && data.screens;
            if (ended || !Array.isArray(listed) || !listed.length || changes !== layoutChanges) {
                return;
            }
            config.screens = listed;
            if (imageWidth && imageHeight
                && JSON.stringify(screensOf(imageWidth, imageHeight)) !== JSON.stringify(screens)) {
                setScreens();
            }
        }).catch(function () {
            // Guessed screens kept
        }).then(function () {
            window.clearTimeout(abortTimer);
            layoutBusy = false;
            revealScreens();
            if (layoutAgain) {
                layoutAgain = false;
                scheduleScreens();
            }
        });
    }

    function scheduleScreens() {
        window.clearTimeout(layoutTimer);
        layoutTimer = window.setTimeout(askScreens, 1000);
    }

    // Active screen scaled to what the column of the other screens leaves; they shrink when they do not fit.
    // The column is sized for its tallest case, so the active screen keeps its size whichever it is
    function fitScreens() {
        var narrow = stage.clientWidth < 900;
        stage.classList.toggle('remote-control-stage-narrow', narrow);
        var style = window.getComputedStyle(stage);
        var gap = parseFloat(style.columnGap) || 0;
        var width = stage.clientWidth - (parseFloat(style.paddingLeft) || 0) - (parseFloat(style.paddingRight) || 0);
        var height = stage.clientHeight - (parseFloat(style.paddingTop) || 0) - (parseFloat(style.paddingBottom) || 0);
        var size = parseFloat(style.getPropertyValue('--remote-control-thumb-width')) || 0;
        var current = screens[activeScreen];
        var shapes = screens.map(function (screen) {
            return screen.height / screen.width;
        });
        var count = shapes.length - 1;
        var tallest = Math.max.apply(null, shapes);
        if (narrow) {
            size = Math.min(size, (width - gap * (count - 1)) / count, height / 4 / tallest);
        } else {
            size = Math.min(size, (height - gap * (count - 1) - 2 * count) / (shapes.reduce(function (sum, shape) {
                return sum + shape;
            }, 0) - Math.min.apply(null, shapes)));
        }
        size = Math.max(Math.floor(size), 1);
        stage.style.setProperty('--remote-control-thumb-size', size + 'px');
        if (narrow) {
            height -= Math.ceil(size * tallest) + 2 + gap;
        } else {
            width -= size + gap;
        }
        var scale = Math.min(Math.max(width, 1) / current.width, Math.max(height, 1) / current.height);
        var left = Math.ceil(current.x * scale);
        var top = Math.ceil(current.y * scale);
        display.scale(scale);
        // Offsets and not a transform: Guacamole.Mouse reads offsetLeft and offsetTop
        screenElement.style.left = -left + 'px';
        screenElement.style.top = -top + 'px';
        viewport.style.width = Math.floor((current.x + current.width) * scale) - left + 'px';
        viewport.style.height = Math.floor((current.y + current.height) * scale) - top + 'px';
    }

    function fit() {
        var width = display.getWidth();
        var height = display.getHeight();
        if (!width || !height) {
            return;
        }
        if (screens.length > 1) {
            fitScreens();
            return;
        }
        display.scale(Math.min(stage.clientWidth / width, stage.clientHeight / height));
    }

    guac.onstatechange = function (state) {
        if (ended) {
            return;
        }
        if (state === Guacamole.Client.State.CONNECTED) {
            sessionUp = true;
            if (layoutWait) {
                revealTimer = window.setTimeout(revealScreens, layoutDelay);
            }
            hideStatus();
            showSession();
            watchThumbs();
            fit();
            drawThumbs();
        } else if (state === Guacamole.Client.State.CONNECTING) {
            showStatus(messages.preparing, false);
        } else if (state === Guacamole.Client.State.WAITING) {
            showStatus(messages.waiting, false);
        } else if (state === Guacamole.Client.State.DISCONNECTED) {
            end(messages.disconnected);
        }
    };

    // Guacamole.Client leaves the errors and the closing of its tunnel unhandled
    guac.onerror = fail;
    tunnel.onerror = fail;
    tunnel.onstatechange = function (state) {
        if (state === Guacamole.Tunnel.State.CLOSED) {
            end(messages.disconnected);
        }
    };

    guac.onrequired = askCredentials;

    credentialsForm.addEventListener('submit', function (e) {
        e.preventDefault();
        sendCredentials();
    });

    // Text copied on the computer; a stream of another type is left unread and ends by itself
    guac.onclipboard = function (stream, mimetype) {
        if (!control || !/^text\//.test(mimetype)) {
            return;
        }
        // Decoded here: Guacamole.StringReader loses the characters outside the basic plane
        var reader = new Guacamole.ArrayBufferReader(stream);
        var decoder = new TextDecoder();
        var text = '';
        var size = 0;
        var oversized = false;
        reader.ondata = function (buffer) {
            size += buffer.byteLength;
            if (oversized || size > clipboardLimit) {
                oversized = true;
                text = '';
            } else {
                text += decoder.decode(buffer, {stream: true});
            }
        };
        reader.onend = function () {
            if (oversized || !text || text === lastSent) {
                return;
            }
            lastReceived = text;
            lastSent = null;
            writeClipboard(text);
        };
    };

    // Paste shortcut or menu of the browser: works without the permission to read
    document.addEventListener('paste', function (e) {
        if (!capturing) {
            return;
        }
        var text = '';
        try {
            text = e.clipboardData.getData('text/plain');
        } catch (error) {
            text = '';
        }
        e.preventDefault();
        sendClipboard(text);
        releasePasteKey(true);
    });

    window.addEventListener('focus', readClipboard);

    // Reading by itself only where the browser tells its permission (Chromium)
    function setClipboardPermission(state) {
        clipboardAuto = state === 'granted' || state === 'prompt';
        clipboardManual = !clipboardAuto;
        showClipboardHint();
        readClipboard();
    }

    clipboardHint.textContent = messages.clipboard.replace('%s', mac ? 'Cmd+V' : 'Ctrl+V');
    if (navigator.clipboard && navigator.clipboard.readText && navigator.permissions && navigator.permissions.query) {
        navigator.permissions.query({name: 'clipboard-read'}).then(function (status) {
            setClipboardPermission(status.state);
            status.onchange = function () {
                setClipboardPermission(status.state);
            };
        }).catch(function () {
            setClipboardPermission('unavailable');
        });
    } else {
        setClipboardPermission('unavailable');
    }

    // A layout read at another image size no longer holds: back to the guess until the next answer.
    // The first size keeps the layout already received; the same size sent again asks nothing
    display.onresize = function () {
        var width = display.getWidth();
        var height = display.getHeight();
        var known = imageWidth > 0 && imageHeight > 0;
        var changed = width !== imageWidth || height !== imageHeight;
        imageWidth = width;
        imageHeight = height;
        if (known && changed) {
            layoutChanges++;
            config.screens = null;
        }
        setScreens();
        if (known && changed) {
            scheduleScreens();
        }
    };

    // Remote pointer drawn by the browser when it can, by the display otherwise
    display.oncursor = function (canvas, x, y) {
        display.showCursor(!mouse.setCursor(canvas, x, y));
    };

    mouse.onEach(['mousedown', 'mousemove', 'mouseup'], function (e) {
        if (control) {
            guac.sendMouseState(e.state, true);
        }
    });

    window.addEventListener('resize', function () {
        fit();
        window.clearTimeout(resizeTimer);
        resizeTimer = window.setTimeout(function () {
            // guacd crashes on a size sent before the VNC connection is up
            if (sessionUp) {
                guac.sendSize(stage.clientWidth, stage.clientHeight);
            }
        }, 300);
    });

    // Keys held when the window loses the focus would stay pressed on the computer
    window.addEventListener('blur', function () {
        metaUsed = true;
        keyboard.reset();
    });

    window.addEventListener('pagehide', function () {
        sendEnd();
        guac.disconnect();
    });

    // Toolbar: one entry per data-action of a .remote-control-action button
    var actions = {
        fullscreen: function () {
            if (document.fullscreenElement) {
                document.exitFullscreen();
            } else {
                document.documentElement.requestFullscreen();
            }
        },
        mode: switchMode,
        ctrlaltdel: function () {
            if (!control) {
                return;
            }
            var keysyms = [0xFFE3, 0xFFE9, 0xFFFF];
            keysyms.forEach(function (keysym) {
                guac.sendKeyEvent(1, keysym);
            });
            keysyms.reverse().forEach(function (keysym) {
                guac.sendKeyEvent(0, keysym);
            });
        },
        disconnect: function () {
            guac.disconnect();
        }
    };

    document.addEventListener('fullscreenchange', function () {
        var label = document.getElementById('remote-control-fullscreen-label');
        if (label) {
            label.textContent = document.fullscreenElement ? config.messages.exitFullscreen : config.messages.fullscreen;
        }
    });

    Array.prototype.forEach.call(document.querySelectorAll('.remote-control-action'), function (button) {
        button.addEventListener('click', function () {
            var action = actions[button.getAttribute('data-action')];
            if (action) {
                action();
            }
            button.blur();
        });
    });

    retryButton.addEventListener('click', function () {
        window.location.reload();
    });

    screenElement.classList.add('remote-control-screen');
    stage.appendChild(screenElement);
    showScreens();
    showMode();

    // The token goes in the request body and is not kept
    var token = config.token;
    delete config.token;
    askScreens();
    // Keep-alive from a worker: the timers of a window in the background are slowed down
    try {
        var keepAliveUrl = URL.createObjectURL(new Blob(['setInterval(function () { postMessage(0); }, 5000);'],
            {type: 'text/javascript'}));
        keepAlive = new Worker(keepAliveUrl);
        URL.revokeObjectURL(keepAliveUrl);
        keepAlive.onmessage = function () {
            tunnel.sendMessage('nop');
        };
    } catch (error) {
        keepAlive = null;
    }
    try {
        guac.connect('token=' + encodeURIComponent(token)
            + '&width=' + stage.clientWidth + '&height=' + stage.clientHeight
            + '&timezone=' + encodeURIComponent(Intl.DateTimeFormat().resolvedOptions().timeZone || ''));
    } catch (status) {
        fail(status);
    }
})();
