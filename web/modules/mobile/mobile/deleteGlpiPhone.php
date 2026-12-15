<?php
require_once("modules/glpi/includes/xmlrpc.php");

$rawId   = $_GET['objectUUID'] ?? ($_POST['objectUUID'] ?? ($_GET['UUID'] ?? ''));
$phoneId = intval(str_replace('UUID', '', $rawId));

if ($phoneId <= 0) {
    new NotifyWidgetFailure(_T("Invalid phone ID", "mobile"));
    header("Location: " . urlStrRedirect("mobile/mobile/glpiPhonesList"));
    exit;
}

if (isset($_POST['bconfirm'])) {
    verifyCSRFToken($_POST);

    if (xmlrpc_delete_phone($phoneId)) {
        new NotifyWidgetSuccess(_T("Phone inventory deleted successfully", "mobile"));
    } else {
        new NotifyWidgetFailure(_T("Failed to delete phone inventory", "mobile"));
    }

    header("Location: " . urlStrRedirect("mobile/mobile/glpiPhonesList"));
    exit;
} else {
    $f = new PopupForm(_T("Delete this phone inventory", "mobile"));
    $f->setLevel('danger');

    $hidden = new HiddenTpl("objectUUID");
    $f->add($hidden, array("value" => "UUID" . $phoneId, "hide" => true));

    $f->addDangerButton("bconfirm");
    $f->addCancelButton("bback");
    $f->display();
}
?>
