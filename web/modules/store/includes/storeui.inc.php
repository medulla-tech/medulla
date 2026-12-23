<?php
/*
 * (c) 2024-2026 Medulla, http://www.medulla-tech.io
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
 * Store - helpers UI partages (labels/badges OS, regroupement par produit).
 */

if (!function_exists('store_os_label')) {

    function store_os_label($os)
    {
        $label = OsIcon::text($os);
        if ($label !== '') {
            return $label;
        }
        return $os !== '' ? ucfirst(strtolower($os)) : '';
    }

    function store_os_badge($os, $href = null)
    {
        $label = store_os_label($os);
        if (OsIcon::text($os) === '') {
            return '<span style="font-size:11px;color:#888;">' . htmlspecialchars($label) . '</span>';
        }
        $img = OsIcon::render($os);
        if ($href !== null && $href !== '') {
            return '<a href="' . htmlspecialchars($href) . '" title="' . htmlspecialchars(_T('Deploy', 'store') . ' ' . $label)
                 . '" style="text-decoration:none;">' . $img . '</a>';
        }
        return $img;
    }

    function store_group_by_product($builds, $subscribedIds = array())
    {
        $products = array();
        foreach ($builds as $b) {
            $key = $b['name'];
            if (!isset($products[$key])) {
                $products[$key] = array(
                    'name'       => $b['name'],
                    'vendor'     => $b['vendor'] ?? '',
                    'category'   => $b['category'] ?? '',
                    'short_desc' => $b['short_desc'] ?? '',
                    'os'         => array(),
                    'build_ids'  => array(),
                    'versions'   => array(),
                    'sizes'      => array(),
                    'uuids'      => array(),
                    'subscribed' => 0,
                    'builds'     => array(),
                );
            }
            $os = strtolower($b['os'] ?? '');
            if ($os !== '' && !in_array($os, $products[$key]['os'])) { $products[$key]['os'][] = $os; }
            $products[$key]['build_ids'][] = intval($b['id']);
            if (!empty($b['version']))      { $products[$key]['versions'][$os] = $b['version']; }
            if (!empty($b['package_uuid'])) { $products[$key]['uuids'][$os] = $b['package_uuid']; }
            if (isset($b['file_size_mb']) && is_numeric($b['file_size_mb'])) { $products[$key]['sizes'][$os] = (int) $b['file_size_mb']; }
            if (in_array($b['id'], $subscribedIds)) { $products[$key]['subscribed']++; }
            $products[$key]['builds'][] = $b;
        }
        return array_values($products);
    }

    function store_catalog_os($products)
    {
        $canonical = array('win', 'linux', 'mac');
        $out = array();
        foreach ($canonical as $o) {
            foreach ($products as $p) {
                if (in_array($o, $p['os'])) { $out[] = $o; break; }
            }
        }
        foreach ($products as $p) {
            foreach ($p['os'] as $o) {
                if (!in_array($o, $out)) { $out[] = $o; }
            }
        }
        return $out;
    }

    function store_software_cell($name, $checkbox = '')
    {
        // With a checkbox the whole cell is its label: a click on the name ticks it
        $tag = $checkbox !== '' ? 'label' : 'span';
        return '<' . $tag . ' class="store-software-cell">' . $checkbox
             . PackageName::render($name) . '</' . $tag . '>';
    }

    function store_version_pill($version)
    {
        return VersionPill::render($version);
    }

    // $allOs : ordre de la colonne OS (store_catalog_os).
    function store_product_version($prod, $allOs = array())
    {
        $versions = $prod['versions'];
        $uniq = array_values(array_unique(array_values($versions)));
        if (count($uniq) === 0) {
            return '-';
        }
        if (count($uniq) === 1) {
            return store_version_pill($uniq[0]);
        }
        $byVersion = array();
        foreach (array_unique(array_merge($allOs, array_keys($versions))) as $os) {
            if (isset($versions[$os])) { $byVersion[$versions[$os]][] = $os; }
        }
        $out = '<span class="store-versions">';
        foreach ($byVersion as $version => $osArr) {
            $out .= '<span class="store-version-item">';
            foreach ($osArr as $os) { $out .= store_os_badge($os); }
            $out .= store_version_pill($version) . '</span>';
        }
        return $out . '</span>';
    }

    function store_size_text($mb)
    {
        // Taille connue au Mo pres : pas de decimale nulle.
        $prefix = $mb < 1 ? '&lt; ' : '';
        return $prefix . str_replace('.0 ', ' ', ByteSize::text(max(1, $mb) * 1024 * 1024));
    }

    // Une taille par groupe d'OS, toujours avec l'icone de l'OS. $allOs : ordre d'affichage (store_catalog_os).
    function store_product_size($prod, $allOs = array())
    {
        $sizes = $prod['sizes'];
        $bySize = array();
        foreach (array_unique(array_merge($allOs, $prod['os'])) as $os) {
            if (!in_array($os, $prod['os'])) { continue; }
            $bySize[isset($sizes[$os]) ? store_size_text($sizes[$os]) : '-'][] = $os;
        }
        if (count($bySize) === 0) {
            return '-';
        }
        $out = '<span class="store-versions store-sizes">';
        foreach ($bySize as $text => $osArr) {
            $out .= '<span class="store-version-item">';
            foreach ($osArr as $os) { $out .= store_os_badge($os); }
            $out .= $text . '</span>';
        }
        return $out . '</span>';
    }

    // Icone d'action standard (td.action) mais qui ouvre une popup JS au lieu de naviguer.
    class StoreDeployAction extends ActionItem
    {
        public function displayWithRight($param, $extraParams = array())
        {
            $name = isset($extraParams['name']) ? $extraParams['name'] : '';
            $options = isset($extraParams['options']) ? $extraParams['options'] : '[]';
            echo '<li class="' . $this->classCss . '">'
               . '<a title="' . htmlspecialchars($this->desc, ENT_QUOTES) . '" href="#" onclick="storeOpenDeploy(this); return false;"'
               . ' data-name="' . htmlspecialchars($name, ENT_QUOTES) . '"'
               . ' data-options="' . htmlspecialchars($options, ENT_QUOTES) . '">&nbsp;</a></li>';
        }
    }

    class StoreUnsubAction extends ActionItem
    {
        public function displayWithRight($param, $extraParams = array())
        {
            $ids = isset($extraParams['ids']) ? $extraParams['ids'] : '';
            echo '<li class="' . $this->classCss . '">'
               . '<a title="' . htmlspecialchars($this->desc, ENT_QUOTES) . '" href="#" onclick="storeUnsubscribe(this); return false;"'
               . ' style="background-image:url(\'img/actions/remove.svg\');"'
               . ' data-ids="' . htmlspecialchars($ids, ENT_QUOTES) . '">&nbsp;</a></li>';
        }
    }
}
?>
