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

$root = $conf["global"]["root"];
?>
</head>
<body>

<div id="wrapper">

<div id="header">



<!--navbar-->
<div id="navbar">
<?php
if (getMMCLogo()) {
?>
<a href="https://medulla-tech.io">
	<img src="<?=getMMCLogo()?>" alt="Medulla" id="logo" width="115" height="45"/>
</a>
<?php
}
?>

<ul>
<?php

autoGenerateNavbar(); //auto generation of navbar for new modules;

if ($_SESSION["login"]=='root') {
    $favact = "_disabled";
} else {
    $favact = "";
}

?>
</ul>
<form class="navbar-logout-form" method="post" action="<?php echo htmlspecialchars($root, ENT_QUOTES, 'UTF-8'); ?>logout/index.php">
    <input type="hidden" name="auth_token" value="<?php echo htmlspecialchars($_SESSION['auth_token'] ?? '', ENT_QUOTES, 'UTF-8'); ?>" />
    <button type="submit" name="delog" value="1" id="navbar-logout" title="<?php echo htmlspecialchars(_("logout") . ' ' . $_SESSION['login'], ENT_QUOTES, 'UTF-8'); ?>">
        <img src="img/other/logout.svg" alt="<?php echo htmlspecialchars(_("Logout"), ENT_QUOTES, 'UTF-8'); ?>" />
    </button>
</form>
</div>
<!--navbar-->



</div>





<div id="overlay" class="overlay" style="display: none"></div>
<div id="popup" class="popup" style="display: none;">
    <div style="float:right"><a href="#" class="popup_close_btn"><img src="img/common/icn_close.png" alt ="[x]"/></a></div>
    <div id="__popup_container"><?php echo  _("If this phrase does not change, your browser is not supported by the MMC application"); ?></div>
</div>

<script>
jQuery("#popup").draggable({ containment: "window", scroll: false });
</script>

<div id="content">
    <div id="section">
