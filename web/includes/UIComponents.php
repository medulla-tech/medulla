<?php
/*
 * (c) 2024-2025 Medulla, http://www.medulla-tech.io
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
 *
 * Shared UI components, reusable by every module.
 *
 * A component escapes what it is given: pass raw values.
 *   render()    returns the HTML of one value
 *   renderAll() returns the HTML of a list column
 *   text()      returns plain text, without markup
 *   show() and display() print the rendering
 * The CSS class of a component is its name in kebab-case, styled in global.css.
 */

/* ------------------------------------------------------------------ */
/* Base                                                                */
/* ------------------------------------------------------------------ */

/**
 * Base of every component: the only place where text is escaped.
 */
abstract class UIComponent
{
    protected static function escape($text)
    {
        return htmlspecialchars((string) $text, ENT_QUOTES | ENT_SUBSTITUTE, 'UTF-8');
    }
}

/**
 * Base of a component shown in a list cell: render() gives the HTML of
 * one value, renderAll() the HTML of a whole column.
 */
abstract class UIValueComponent extends UIComponent
{
    public static function renderAll($values)
    {
        if (!is_array($values)) {
            return $values;
        }
        return array_map(array(static::class, 'render'), $values);
    }
}

/* ------------------------------------------------------------------ */
/* General components                                                  */
/* ------------------------------------------------------------------ */

/**
 * Message shown in place of a list that has nothing to display.
 * EmptyStateBox::show($title, $description): **text** of the description is bold.
 */
class EmptyStateBox extends UIComponent
{
    private $title;
    private $description;

    public function __construct($title, $description = '')
    {
        $this->title = $title;
        $this->description = $description;
    }

    public function render()
    {
        $html = '<div class="empty-state-box-title">' . self::escape($this->title) . '</div>';
        if (!empty($this->description)) {
            $description = preg_replace('/\*\*([^*\r\n]+?)\*\*/', '<strong>$1</strong>', self::escape($this->description));
            $html .= '<div class="empty-state-box-description">' . $description . '</div>';
        }
        return '<div class="empty-state-box">' . $html . '</div>';
    }

    public function display()
    {
        echo $this->render();
    }

    public static function show($title, $description = '')
    {
        $box = new self($title, $description);
        $box->display();
    }
}

/**
 * Full-page message shown in place of a module that cannot be used.
 * A subclass gives its texts through box(); the support address closes it.
 */
abstract class FullPageBox extends UIComponent
{
    const SUPPORT_EMAIL = 'medulla@medulla-tech.io';

    abstract public static function render();

    public static function show()
    {
        echo static::render();
    }

    /**
     * @param string $title
     * @param string $body    HTML placed above the contact sentence
     * @param string $contact sentence whose %s receives the support address
     */
    protected static function box($title, $body, $contact)
    {
        $email = '<a href="mailto:' . self::SUPPORT_EMAIL . '">' . self::SUPPORT_EMAIL . '</a>';
        return '<div class="full-page-box"><div class="empty-state-box">'
             . '<div class="empty-state-box-title">' . $title . '</div>'
             . '<div class="empty-state-box-description">' . $body
             . '<p class="full-page-box-contact">' . sprintf($contact, $email) . '</p>'
             . '</div></div></div>';
    }

    protected static function paragraphs(array $texts)
    {
        return '<p>' . implode('</p><p>', $texts) . '</p>';
    }
}

/**
 * Message of a module that needs an active support contract.
 * ContractRequiredBox::show();
 */
class ContractRequiredBox extends FullPageBox
{
    public static function render()
    {
        $included = array(
            _T("Technical support and assistance", "base"),
            _T("Access to new features requiring an active support contract", "base"),
            _T("Participation in the continuous improvement of the solution", "base"),
        );
        return self::box(
            _T("This feature requires an active support contract.", "base"),
            self::paragraphs(array(
                _T("This module relies on advanced processing (vulnerability analysis, data correlation, state computation) performed on Medulla servers.", "base"),
                _T("The support contract funds the infrastructure required for this processing and its operational maintenance.", "base"),
            ))
            . '<p class="full-page-box-list-intro">' . _T("The support contract also includes:", "base") . '</p>'
            . '<ul><li>' . implode('</li><li>', $included) . '</li></ul>',
            _T("To activate these features, please subscribe to a support contract by contacting us at: %s", "base")
        );
    }
}

/**
 * Message of the security module when the CVE Central service refuses access.
 * ServiceUnavailableBox::show();
 */
class ServiceUnavailableBox extends FullPageBox
{
    public static function render()
    {
        return self::box(
            _T("Security service is currently unavailable.", "base"),
            self::paragraphs(array(
                _T("The CVE Central service could not validate access at this time.", "base"),
                _T("Please verify connectivity and security module configuration, then try again.", "base"),
            )),
            _T("If the problem persists, contact support at: %s", "base")
        );
    }
}

/**
 * Row of counter cards summing up a page.
 * $cards = new StatCards(); $cards->addCard(12, $label, 'critical', array('href' => $url)); $cards->display();
 */
class StatCards extends UIComponent
{
    private static $variants = array('critical', 'high', 'medium', 'low', 'info', 'exploited', 'neutral');
    private $cards = array();

    /**
     * Options, all escaped here except link_html:
     * - total     (int)    shown as " / N" next to the value
     * - href      (string) URL, the whole card becomes a link
     * - link_html (string) raw HTML replacing the value, typically an
     *                      ActionAjaxPopup link covering the whole card; the
     *                      caller builds it safe. Ignored when href is set.
     * - title     (string) tooltip on the card
     * - date      (bool)   smaller value, for a date
     *
     * @param int|string $value   an integer is printed as is
     * @param string     $label
     * @param string     $variant critical|high|medium|low|info|exploited|neutral
     * @param array      $options
     */
    public function addCard($value, $label, $variant = 'neutral', array $options = array())
    {
        if (!in_array($variant, self::$variants, true)) {
            $variant = 'neutral';
        }
        $this->cards[] = array(
            'value'   => $value,
            'label'   => $label,
            'variant' => $variant,
            'options' => $options,
        );
    }

    public function render()
    {
        return '<div class="stat-cards">' . implode('', array_map(array($this, 'card'), $this->cards)) . '</div>';
    }

    public function display()
    {
        echo $this->render();
    }

    private function card(array $card)
    {
        $opt = $card['options'];
        $href = isset($opt['href']) ? (string) $opt['href'] : '';
        $linkHtml = ($href === '' && isset($opt['link_html'])) ? (string) $opt['link_html'] : '';

        $classes = 'stat-card';
        if ($card['variant'] !== 'neutral') {
            $classes .= ' stat-card-' . $card['variant'];
        }
        if ($href !== '' || $linkHtml !== '') {
            $classes .= ' stat-card-clickable';
        }
        $attributes = ' class="' . $classes . '"'
                    . ($href !== '' ? ' href="' . self::escape($href) . '"' : '')
                    . (!empty($opt['title']) ? ' title="' . self::escape($opt['title']) . '"' : '');

        if ($linkHtml !== '') {
            $value = $linkHtml;
        } elseif (is_int($card['value'])) {
            $value = (string) $card['value'];
        } else {
            $value = self::escape($card['value']);
        }
        if (isset($opt['total'])) {
            $value .= '<span class="stat-card-total"> / ' . intval($opt['total']) . '</span>';
        }

        $tag = $href !== '' ? 'a' : 'div';
        return '<' . $tag . $attributes . '>'
             . '<div class="stat-card-value' . (!empty($opt['date']) ? ' stat-card-date' : '') . '">' . $value . '</div>'
             . '<div class="stat-card-label">' . self::escape($card['label']) . '</div>'
             . '</' . $tag . '>';
    }
}

/**
 * Icons of the systems named by a "win,linux,mac" value; a system that
 * has no icon is written as text.
 * OsIcon::render($package['targetos']); OsIcon::text('win') gives "Windows".
 */
class OsIcon extends UIValueComponent
{
    private static $names = array('win' => 'Windows', 'linux' => 'Linux', 'mac' => 'macOS');
    private static $aliases = array('windows' => 'win', 'macos' => 'mac', 'darwin' => 'mac');

    /**
     * @param string $targetos   comma separated, case and spaces ignored
     * @param string $extraClass CSS class added next to .os-icon
     */
    public static function render($targetos, $extraClass = '')
    {
        $icons = '';
        $unknown = array();
        foreach (self::systems($targetos) as $os) {
            if (self::key($os) !== '') {
                $icons .= self::icon($os, $extraClass);
            } else {
                $unknown[] = $os;
            }
        }
        return trim($icons . ' ' . self::escape(implode(', ', $unknown)));
    }

    /**
     * Name of one system, empty string when it is not a known one.
     */
    public static function text($os)
    {
        $key = self::key($os);
        return $key !== '' ? self::$names[$key] : '';
    }

    /**
     * Systems of a targetos value, without duplicates: win, linux or mac,
     * and any other value as it was written.
     */
    public static function systems($targetos)
    {
        $systems = array();
        foreach (explode(',', (string) $targetos) as $os) {
            $os = trim($os);
            if ($os === '') {
                continue;
            }
            $key = self::key($os);
            $systems[$key !== '' ? $key : strtolower($os)] = $key !== '' ? $key : $os;
        }
        return array_values($systems);
    }

    private static function key($os)
    {
        $os = strtolower(trim((string) $os));
        if (isset(self::$aliases[$os])) {
            $os = self::$aliases[$os];
        }
        return isset(self::$names[$os]) ? $os : '';
    }

    private static function icon($key, $extraClass)
    {
        $class = 'os-icon' . ($extraClass !== '' ? ' ' . self::escape($extraClass) : '');
        $name = self::$names[$key];
        return '<img class="' . $class . '" src="img/os/' . $key . '.svg" width="18" height="18" '
             . 'title="' . $name . '" alt="' . $name . '"/>';
    }
}

/**
 * Version number in a pill, nothing when the version is empty.
 * VersionPill::render($package['version']);
 */
class VersionPill extends UIValueComponent
{
    public static function render($version)
    {
        $version = trim((string) $version);
        if ($version === '') {
            return '';
        }
        return '<span class="version-pill">' . self::escape($version) . '</span>';
    }
}

/**
 * Size in bytes written with the unit that fits, base 1024.
 * ByteSize::text(512) gives "512 B", ByteSize::text(12897485) gives "12.3 MB".
 */
class ByteSize extends UIComponent
{
    /**
     * @param int|float|string|null $bytes anything not numeric or negative counts as 0
     */
    public static function text($bytes)
    {
        $value = is_numeric($bytes) ? (float) $bytes : 0.0;
        if ($value < 0) {
            $value = 0.0;
        }
        if ($value < 1024) {
            return sprintf('%d %s', floor($value), _T("B", "base"));
        }
        $units = array(_T("KB", "base"), _T("MB", "base"), _T("GB", "base"), _T("TB", "base"));
        $last = count($units) - 1;
        $value /= 1024;
        for ($i = 0; $i < $last && round($value, 1) >= 1024; $i++) {
            $value /= 1024;
        }
        return number_format($value, 1, '.', '') . ' ' . $units[$i];
    }
}

/**
 * Multiple selection on a ListInfos table: a checkbox in the first cell of
 * each row, a bar to delete the selection, a confirmation popup.
 * $bar = new BulkSelectBar($deleteUrl); $bar->addItem($id, $name) or addEmpty() per row; $bar->display() after the list.
 */
class BulkSelectBar extends UIComponent
{
    private $deleteUrl;
    private $itemType;
    private $cssClass;
    private $i18n;
    private $items = array();
    private $tableSelector = '.listinfos';
    private $batchSize = 0;

    public function __construct($deleteUrl, $itemType = '0', $cssClass = 'bulk-select', $i18n = array())
    {
        $this->deleteUrl = $deleteUrl;
        $this->itemType = $itemType;
        $this->cssClass = $cssClass;
        $this->i18n = array_merge(array(
            'deleteSelected'    => _T("Delete selected", "dyngroup"),
            'cancel'            => _T("Cancel", "dyngroup"),
            'selectionMode'     => _T("Selection mode", "dyngroup"),
            'confirmDeleteOne'  => _T("Delete this item?", "dyngroup"),
            'confirmDeleteMany' => _T("Delete %d items?", "dyngroup"),
            'confirm'           => _T("Delete", "dyngroup"),
            'partialErrors'     => _T("Some items could not be deleted:", "dyngroup"),
            'deleteError'       => _T("An error occurred while deleting.", "dyngroup"),
            'close'             => _T("Close", "dyngroup"),
            'progress'          => _T("Deleting: %d of %d", "dyngroup"),
            'batchSummary'      => _T("%d of %d deleted.", "dyngroup"),
        ), $i18n);
    }

    /**
     * Send the selection in successive requests of $size items, with a
     * progress line in the popup. Off by default: one request for everything.
     */
    public function setBatchSize($size)
    {
        $this->batchSize = max(0, (int) $size);
    }

    /**
     * Binds the bar to one table. A page showing several lists needs it:
     * by default the first table of the document is equipped.
     */
    public function setTableSelector($selector)
    {
        $this->tableSelector = (string) $selector;
    }

    /**
     * Row with a checkbox. $note follows the name in the confirmation popup.
     */
    public function addItem($id, $name, $note = '')
    {
        $this->items[] = array('id' => (string) $id, 'name' => (string) $name, 'note' => (string) $note);
    }

    /**
     * Row without a checkbox.
     */
    public function addEmpty()
    {
        $this->items[] = null;
    }

    public function render()
    {
        return $this->bar() . $this->script();
    }

    /**
     * To call after the display of the list.
     */
    public function display()
    {
        echo $this->render();
    }

    private function id($part)
    {
        return self::escape($this->cssClass) . '-bulk-' . $part;
    }

    /**
     * The delete button keeps its inline display: the script shows it by
     * clearing that property.
     */
    private function bar()
    {
        return '<div id="' . $this->id('bar') . '" class="bulk-select-bar">'
             . '<button id="' . $this->id('btn') . '" class="btnPrimary" type="button" style="display: none;">'
             . '<span>' . self::escape($this->i18n['deleteSelected']) . ' (<span id="' . $this->id('count') . '">0</span>)</span>'
             . '</button>'
             . '<button id="' . $this->id('cancel') . '" class="btnSecondary" type="button">'
             . self::escape($this->i18n['cancel'])
             . '</button>'
             . '</div>';
    }

    /**
     * JSON placed in a quoted string of the script. Names come from users
     * or agents: the hex flags keep '<' and quotes out of the source,
     * JSON.parse hands the original characters back to the page.
     */
    private static function jsJson($value)
    {
        return addslashes(json_encode($value, JSON_HEX_TAG | JSON_HEX_AMP | JSON_HEX_APOS | JSON_HEX_QUOT));
    }

    private function script()
    {
        $jsDeleteUrl     = addslashes($this->deleteUrl);
        $jsItemType      = addslashes(clean_xss($this->itemType));
        $jsCssClass      = addslashes($this->cssClass);
        $jsTableSel      = addslashes($this->tableSelector);
        $jsBarId         = addslashes($this->id('bar'));
        $jsBtnId         = addslashes($this->id('btn'));
        $jsCountId       = addslashes($this->id('count'));
        $jsCancelId      = addslashes($this->id('cancel'));
        $jsSelectionMode = addslashes($this->i18n['selectionMode']);
        $jsPartialErrors = addslashes($this->i18n['partialErrors']);
        $jsDeleteError   = addslashes($this->i18n['deleteError']);
        $jsClose         = addslashes($this->i18n['close']);
        $jsItemsJson     = self::jsJson($this->items);
        $jsConfirmTexts  = self::jsJson(array(
            'one'     => $this->i18n['confirmDeleteOne'],
            'many'    => $this->i18n['confirmDeleteMany'],
            'confirm' => $this->i18n['confirm'],
            'cancel'  => $this->i18n['cancel'],
        ));
        // The bar posts to a page that changes data: without the CSRF token
        // that page cannot call verifyCSRFToken().
        $jsAuthToken     = addslashes($_SESSION['auth_token'] ?? '');
        // Empty unless setBatchSize() was called: the script is then unchanged.
        $jsBatch         = $this->batchScript();

        return <<<SCRIPT
<script type="text/javascript">
(function() {
    var table = document.querySelector('{$jsTableSel}');
    if (!table) return;

    var deleteUrl  = '{$jsDeleteUrl}';
    var itemType   = '{$jsItemType}';
    var cssClass   = '{$jsCssClass}';
    var items      = JSON.parse('{$jsItemsJson}');
    var confirmTexts = JSON.parse('{$jsConfirmTexts}');
    var authToken  = '{$jsAuthToken}';

    var bulkBar   = document.getElementById('{$jsBarId}');
    var bulkBtn   = document.getElementById('{$jsBtnId}');
    var bulkCount = document.getElementById('{$jsCountId}');
    var cancelBtn = document.getElementById('{$jsCancelId}');
    var bulkMode  = false;

    var headerRow = table.querySelector('thead tr');
    var bodyRows  = table.querySelectorAll('tr.alternate');

    // Create select-all checkbox
    var selectAll = document.createElement('input');
    selectAll.type = 'checkbox';
    selectAll.id = cssClass + '-select-all';

    // Inject checkboxes into first cell of each body row
    for (var i = 0; i < bodyRows.length; i++) {
        if (i >= items.length || !items[i]) continue;
        var nameCell = bodyRows[i].children[0];
        if (!nameCell) continue;
        var checkbox = document.createElement('input');
        checkbox.type = 'checkbox';
        checkbox.className = cssClass;
        checkbox.value = items[i].id;
        checkbox.setAttribute('data-name', items[i].name);
        if (items[i].note) checkbox.setAttribute('data-bulk-note', items[i].note);
        var wrapper = document.createElement('span');
        wrapper.className = 'bulk-check-inline';
        wrapper.style.cssText = 'display:none; margin-right:8px; vertical-align:middle;';
        wrapper.appendChild(checkbox);
        nameCell.insertBefore(wrapper, nameCell.firstChild);
    }

    // Toggle icon + select-all in first header cell
    var headerSpan = headerRow.children[0].querySelector('span');
    var selectAllWrapper = document.createElement('span');
    selectAllWrapper.className = 'bulk-check-inline';
    selectAllWrapper.style.cssText = 'display:none; margin-right:8px; vertical-align:middle;';
    selectAllWrapper.appendChild(selectAll);

    var toggleIcon = document.createElement('span');
    toggleIcon.title = '{$jsSelectionMode}';
    toggleIcon.style.cssText = 'cursor:pointer; opacity:0.45; display:inline-block; vertical-align:middle; margin-right:6px; transition:opacity 0.15s;';
    toggleIcon.innerHTML = '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><polyline points="9 11 12 14 22 4"/><path d="M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11"/></svg>';
    toggleIcon.addEventListener('mouseenter', function() { this.style.opacity = '1'; });
    toggleIcon.addEventListener('mouseleave', function() { if (!bulkMode) this.style.opacity = '0.45'; });

    if (headerSpan) {
        headerSpan.insertBefore(selectAllWrapper, headerSpan.firstChild);
        headerSpan.insertBefore(toggleIcon, headerSpan.firstChild);
    }

    function setBulkMode(on) {
        bulkMode = on;
        var inlines = table.querySelectorAll('.bulk-check-inline');
        for (var j = 0; j < inlines.length; j++) inlines[j].style.display = on ? 'inline-block' : 'none';
        toggleIcon.style.display = on ? 'none' : 'inline-block';
        bulkBar.style.display = on ? 'flex' : 'none';
        // Toggle flex layout on first cells so checkbox stays on same line
        for (var j = 0; j < bodyRows.length; j++) {
            var fc = bodyRows[j].children[0];
            if (fc) { if (on) fc.classList.add('bulk-active'); else fc.classList.remove('bulk-active'); }
        }
        if (!on) {
            selectAll.checked = false;
            var boxes = document.querySelectorAll('.' + cssClass);
            for (var j = 0; j < boxes.length; j++) boxes[j].checked = false;
            bulkBtn.style.display = 'none';
            toggleIcon.style.opacity = '0.45';
        }
    }

    toggleIcon.addEventListener('click', function() { setBulkMode(true); });
    if (cancelBtn) cancelBtn.addEventListener('click', function() { setBulkMode(false); });

    function updateBulkBar() {
        var n = document.querySelectorAll('.' + cssClass + ':checked').length;
        bulkCount.textContent = n;
        bulkBtn.style.display = n > 0 ? '' : 'none';
    }

    if (selectAll) {
        selectAll.addEventListener('change', function() {
            var boxes = document.querySelectorAll('.' + cssClass);
            for (var j = 0; j < boxes.length; j++) boxes[j].checked = this.checked;
            updateBulkBar();
        });
    }
    document.addEventListener('change', function(e) {
        if (!e.target.classList.contains(cssClass)) return;
        updateBulkBar();
        if (selectAll) {
            var boxes = document.querySelectorAll('.' + cssClass);
            var all = true;
            for (var j = 0; j < boxes.length; j++) { if (!boxes[j].checked) { all = false; break; } }
            selectAll.checked = all;
        }
    });

    function escapeHtml(t) { var d = document.createElement('div'); d.appendChild(document.createTextNode(t)); return d.innerHTML; }

    function doBulkDelete(ids) {
        var params = 'auth_token=' + encodeURIComponent(authToken);
        params += '&type=' + encodeURIComponent(itemType);
        for (var j = 0; j < ids.length; j++) { params += '&gid[]=' + encodeURIComponent(ids[j]); }
        var xhr = new XMLHttpRequest();
        xhr.open('POST', deleteUrl, true);
        xhr.setRequestHeader('Content-Type', 'application/x-www-form-urlencoded');
        xhr.onreadystatechange = function() {
            if (xhr.readyState !== 4) return;
            closePopup();
            if (xhr.status === 200) {
                try {
                    var resp = JSON.parse(xhr.responseText);
                    if (resp.errors && resp.errors.length > 0) {
                        var h = '<div style="padding:10px"><div class="alert alert-warning"><strong>{$jsPartialErrors}</strong><ul style="text-align:left;margin:10px 0">';
                        for (var k = 0; k < resp.errors.length; k++) h += '<li>' + escapeHtml(resp.errors[k]) + '</li>';
                        h += '</ul></div><div style="text-align:center"><button class="btn btnSecondary" onclick="closePopup();window.location.reload();return false">{$jsClose}</button></div></div>';
                        PopupWindow(null, null, 0, null, h);
                        return;
                    }
                } catch(e) {}
                window.location.reload();
            } else {
                PopupWindow(null, null, 0, null, '<div style="padding:10px"><div class="alert alert-danger">{$jsDeleteError}</div><div style="text-align:center"><button class="btn btnSecondary" onclick="closePopup();return false">{$jsClose}</button></div></div>');
            }
        };
        xhr.send(params);
    }

    function el(tag, className, text) {
        var node = document.createElement(tag);
        if (className) node.className = className;
        if (text) node.textContent = text;
        return node;
    }

    if (bulkBtn) {
        bulkBtn.addEventListener('click', function() {
            var checked = document.querySelectorAll('.' + cssClass + ':checked');
            if (!checked.length) return;
            var ids = [];
            var content = document.createDocumentFragment();
            var question = checked.length === 1 ? confirmTexts.one : confirmTexts.many.replace('%d', checked.length);
            content.appendChild(el('h2', 'popup-title-danger', question));
            var body = el('div', 'bulk-confirm');
            var list = el('ul', 'bulk-confirm-list');
            for (var j = 0; j < checked.length; j++) {
                ids.push(checked[j].value);
                var row = el('li');
                row.appendChild(el('span', 'bulk-confirm-name', checked[j].getAttribute('data-name')));
                var note = checked[j].getAttribute('data-bulk-note');
                if (note) row.appendChild(el('span', 'bulk-confirm-note', note));
                list.appendChild(row);
            }
            body.appendChild(list);
            var actions = el('div', 'bulk-confirm-actions');
            var confirmBtn = el('button', 'btnDanger', confirmTexts.confirm);
            confirmBtn.type = 'button';
            confirmBtn.addEventListener('click', function() { doBulkDelete(ids); });
            var cancelPopupBtn = el('button', 'btnSecondary', confirmTexts.cancel);
            cancelPopupBtn.type = 'button';
            cancelPopupBtn.addEventListener('click', function() { closePopup(); });
            actions.appendChild(confirmBtn);
            actions.appendChild(cancelPopupBtn);
            body.appendChild(actions);
            content.appendChild(body);
            PopupWindow(null, null, 400, null, content);
        });
    }{$jsBatch}
})();
</script>
SCRIPT;
    }

    /**
     * Script replacing the single request by successive ones. Each request
     * adds batch_total, batch_sent and batch_done to the usual fields; a
     * numeric "done" in the answers is summed for the final report.
     */
    private function batchScript()
    {
        if ($this->batchSize < 1) {
            return '';
        }
        $size  = $this->batchSize;
        $texts = addslashes(json_encode(
            [
                'progress' => $this->i18n['progress'],
                'summary'  => $this->i18n['batchSummary'],
                'title'    => $this->i18n['partialErrors'],
                'error'    => $this->i18n['deleteError'],
                'close'    => $this->i18n['close'],
            ],
            JSON_HEX_TAG | JSON_HEX_AMP | JSON_HEX_APOS | JSON_HEX_QUOT
        ));

        return <<<SCRIPT

    doBulkDelete = function(ids) {
        var batchSize = {$size};
        var batchTexts = JSON.parse('{$texts}');
        var total = ids.length, sent = 0, done = 0, counted = false, errors = [];

        var names = {};
        var boxes = document.querySelectorAll('.' + cssClass + ':checked');
        for (var j = 0; j < boxes.length; j++) names[boxes[j].value] = boxes[j].getAttribute('data-name');

        var progress = el('p', 'bulk-confirm-progress');
        var body = document.querySelector('#__popup_container .bulk-confirm');
        if (body) {
            var buttons = body.querySelectorAll('button');
            for (var j = 0; j < buttons.length; j++) buttons[j].disabled = true;
            body.insertBefore(progress, body.querySelector('.bulk-confirm-actions'));
        }

        function fill(text, a, b) { return text.replace('%d', a).replace('%d', b); }

        function finish() {
            closePopup();
            if (!errors.length) { window.location.reload(); return; }
            if (counted) errors.unshift(fill(batchTexts.summary, done, total));
            var content = document.createDocumentFragment();
            content.appendChild(el('h2', 'popup-title-warning', batchTexts.title));
            var report = el('div', 'bulk-confirm');
            var list = el('ul', 'bulk-confirm-list');
            for (var k = 0; k < errors.length; k++) {
                var row = el('li');
                row.appendChild(el('span', 'bulk-confirm-name', errors[k]));
                list.appendChild(row);
            }
            report.appendChild(list);
            var actions = el('div', 'bulk-confirm-actions');
            var closeBtn = el('button', 'btnSecondary', batchTexts.close);
            closeBtn.type = 'button';
            closeBtn.addEventListener('click', function() { closePopup(); window.location.reload(); });
            actions.appendChild(closeBtn);
            report.appendChild(actions);
            content.appendChild(report);
            PopupWindow(null, null, 520, null, content);
        }

        function next() {
            if (sent >= total) { finish(); return; }
            var batch = ids.slice(sent, sent + batchSize);
            progress.textContent = fill(batchTexts.progress, sent + batch.length, total);
            var params = 'auth_token=' + encodeURIComponent(authToken);
            params += '&type=' + encodeURIComponent(itemType);
            params += '&batch_total=' + total + '&batch_sent=' + sent + '&batch_done=' + done;
            for (var k = 0; k < batch.length; k++) { params += '&gid[]=' + encodeURIComponent(batch[k]); }
            var xhr = new XMLHttpRequest();
            xhr.open('POST', deleteUrl, true);
            xhr.setRequestHeader('Content-Type', 'application/x-www-form-urlencoded');
            xhr.onreadystatechange = function() {
                if (xhr.readyState !== 4) return;
                var resp = null;
                if (xhr.status === 200) { try { resp = JSON.parse(xhr.responseText); } catch(e) {} }
                if (resp && typeof resp === 'object') {
                    if (typeof resp.done === 'number') { done += resp.done; counted = true; }
                    if (resp.errors && resp.errors.length) {
                        for (var k = 0; k < resp.errors.length; k++) errors.push(String(resp.errors[k]));
                    }
                } else {
                    var failed = [];
                    for (var k = 0; k < batch.length; k++) failed.push(names[batch[k]] || batch[k]);
                    errors.push(batchTexts.error + ' (' + failed.join(', ') + ')');
                }
                sent += batch.length;
                next();
            };
            xhr.send(params);
        }

        next();
    };
SCRIPT;
    }
}

/* ------------------------------------------------------------------ */
/* Package components                                                  */
/* ------------------------------------------------------------------ */

/**
 * Description of a package in a list, repeated in a tooltip.
 * PackageDescription::render($package['description']);
 */
class PackageDescription extends UIValueComponent
{
    public static function render($description)
    {
        $description = self::escape($description);
        return '<span class="package-description" title="' . $description . '">' . $description . '</span>';
    }
}

/**
 * Name of a package after its icon, for the first column of a list.
 * PackageName::render($name); renderWithFiles() adds the mode and the files in a tooltip.
 */
class PackageName extends UIValueComponent
{
    /**
     * @param string|null $name
     * @param string      $tooltip  shown on the name, line breaks kept
     * @param bool        $readOnly icon of a package that cannot be edited
     */
    public static function render($name, $tooltip = '', $readOnly = false)
    {
        $tooltip = (string) $tooltip;
        $title = $tooltip !== '' ? ' title="' . self::escape($tooltip) . '"' : '';
        return '<img class="package-name-icon" src="img/other/' . ($readOnly ? 'package_ro' : 'package') . '.svg" '
             . 'width="25" height="25" alt=""/>'
             . '<span' . $title . '>' . self::escape($name) . '</span>';
    }

    /**
     * A package neither expert nor standard is manual, shown read-only.
     *
     * @param string|null $name
     * @param string|null $metagenerator expert, standard or manual
     * @param int|null    $fileCount     null when the files are not known: the tooltip gives the mode only
     * @param string      $fileList      one file per line
     */
    public static function renderWithFiles($name, $metagenerator, $fileCount = null, $fileList = '')
    {
        $readOnly = false;
        switch ((string) $metagenerator) {
            case 'expert':
                $tooltip = _T("Package in expert mode", "base");
                break;
            case 'standard':
                $tooltip = _T("Package in standard mode", "base");
                break;
            default:
                $tooltip = _T("Package in manual mode", "base");
                $readOnly = true;
        }
        if ($fileCount !== null) {
            $tooltip .= "\n" . sprintf(_T("%s files:", "base"), $fileCount) . "\n" . $fileList;
        }
        return self::render($name, $tooltip, $readOnly);
    }
}
