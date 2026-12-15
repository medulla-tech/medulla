<?php
require("graph/navbar.inc.php");
require("localSidebar.php");
require_once("modules/mobile/includes/xmlrpc.php");
require_once("modules/imaging/includes/class_form.php");

$configId = isset($_GET['id']) ? $_GET['id'] : '';
if ($configId === '') {
    new NotifyWidgetFailure(_T("Configuration ID is missing", "mobile"));
    header("Location: " . urlStrRedirect("mobile/mobile/configurations"));
    exit;
}

$config = xmlrpc_get_hmdm_configuration_by_id($configId);
$configName = isset($config['name']) ? $config['name'] : _T("Configuration details", "mobile");

$notifyMessage = null;
$notifyError = null;
if ($_SERVER['REQUEST_METHOD'] === 'POST') {
    if (isset($_POST['bcancel'])) {
        header("Location: " . urlStrRedirect("mobile/mobile/configurations"));
        exit;
    }
    if (isset($_POST['bsave']) || isset($_POST['bsaveexit'])) {
        verifyCSRFToken($_POST);

        $payload = array(
            'id' => intval($configId)
        );
        
        if (isset($_POST['config_name'])) {
            $payload['name'] = $_POST['config_name'];
        }
        if (isset($_POST['config_description'])) {
            $payload['description'] = $_POST['config_description'];
        }
        if (isset($_POST['config_password'])) {
            $payload['password'] = $_POST['config_password'];
        }
        
        if (isset($_POST['config_location_tracking'])) {
            $payload['requestUpdates'] = $_POST['config_location_tracking'];
        }
        if (isset($_POST['config_app_permissions'])) {
            $payload['appPermissions'] = $_POST['config_app_permissions'];
        }
        
        if (isset($_POST['config_push_options'])) {
            $payload['pushOptions'] = $_POST['config_push_options'];
        }
        if (isset($_POST['config_keepalive_time'])) {
            $payload['keepaliveTime'] = intval($_POST['config_keepalive_time']);
        }
        
        $radioFields = array(
            'config_gps' => 'gps',
            'config_bluetooth' => 'bluetooth',
            'config_wifi' => 'wifi',
            'config_mobile_data' => 'mobileData'
        );
        foreach ($radioFields as $formField => $apiField) {
            if (isset($_POST[$formField])) {
                $val = $_POST[$formField];
                if ($val === '') {
                    $payload[$apiField] = null;
                } else {
                    $payload[$apiField] = ($val === '1');
                }
            }
        }
        
        $checkboxFields = array(
            'config_usb_storage' => 'usbStorage',
            'config_manage_timeout' => 'manageTimeout',
            'config_lock_volume' => 'lockVolume',
            'config_manage_volume' => 'manageVolume',
            'config_schedule_app_update' => 'scheduleAppUpdate',
            'config_show_wifi' => 'showWifi',
            'config_run_default_launcher' => 'runDefaultLauncher',
            'config_disable_screenshots' => 'disableScreenshots',
            'config_autostart_foreground' => 'autostartForeground'
        );
        foreach ($checkboxFields as $formField => $apiField) {
            $payload[$apiField] = isset($_POST[$formField]);
        }
        
        if (isset($_POST['config_brightness'])) {
            $val = $_POST['config_brightness'];
            if ($val === '') {
                $payload['autoBrightness'] = null;
            } elseif ($val === '0') {
                $payload['autoBrightness'] = false;
                if (isset($_POST['config_brightness_value'])) {
                    $payload['brightness'] = intval($_POST['config_brightness_value']);
                }
            } else {
                $payload['autoBrightness'] = true;
            }
        }
        
        if (isset($_POST['config_timeout']) && $_POST['config_timeout'] !== '') {
            $payload['timeout'] = intval($_POST['config_timeout']);
        }
        
        if (isset($_POST['config_volume']) && $_POST['config_volume'] !== '') {
            $payload['volume'] = intval($_POST['config_volume']);
        }
        
        if (isset($_POST['config_timezone_mode'])) {
            $tzMode = $_POST['config_timezone_mode'];
            if ($tzMode === 'manual' && isset($_POST['config_time_zone'])) {
                $payload['timeZone'] = $_POST['config_time_zone'];
            } elseif ($tzMode === 'auto') {
                $payload['timeZone'] = 'auto';
            } else {
                $payload['timeZone'] = '';
            }
        }
        
        if (isset($_POST['config_system_update'])) {
            $payload['systemUpdateType'] = intval($_POST['config_system_update']);
        }
        if (isset($_POST['config_system_update_from'])) {
            $payload['systemUpdateFrom'] = $_POST['config_system_update_from'];
        }
        if (isset($_POST['config_system_update_to'])) {
            $payload['systemUpdateTo'] = $_POST['config_system_update_to'];
        }
        
        if (isset($_POST['config_app_update_from'])) {
            $payload['appUpdateFrom'] = $_POST['config_app_update_from'];
        }
        if (isset($_POST['config_app_update_to'])) {
            $payload['appUpdateTo'] = $_POST['config_app_update_to'];
        }
        
        if (isset($_POST['config_download_updates'])) {
            $payload['downloadUpdates'] = $_POST['config_download_updates'];
        }
        if (isset($_POST['config_password_mode'])) {
            $payload['passwordMode'] = $_POST['config_password_mode'];
        }
        
        // MDM Settings
        $mdmCheckboxFields = array(
            'config_kiosk_mode' => 'kioskMode',
            'config_mobile_enrollment' => 'mobileEnrollment',
            'config_encrypt_device' => 'encryptDevice',
            'config_permissive' => 'permissive',
            'config_lock_safe_settings' => 'lockSafeSettings',
            'config_kiosk_home' => 'kioskHome',
            'config_kiosk_recents' => 'kioskRecents',
            'config_kiosk_notifications' => 'kioskNotifications',
            'config_kiosk_system_info' => 'kioskSystemInfo',
            'config_kiosk_keyguard' => 'kioskKeyguard',
            'config_kiosk_lock_buttons' => 'kioskLockButtons',
            'config_kiosk_exit' => 'kioskExit'
        );
        foreach ($mdmCheckboxFields as $formField => $apiField) {
            $payload[$apiField] = isset($_POST[$formField]);
        }
        
        $designCheckboxFields = array(
            'config_use_default_design' => 'useDefaultDesignSettings',
            'config_display_status' => 'displayStatus'
        );
        foreach ($designCheckboxFields as $formField => $apiField) {
            $payload[$apiField] = isset($_POST[$formField]);
        }

        $designTextFields = array(
            'config_text_color' => 'textColor',
            'config_background_color' => 'backgroundColor',
            'config_background_image_url' => 'backgroundImageUrl',
            'config_icon_size' => 'iconSize',
            'config_desktop_title_mode' => 'desktopHeader',
            'config_desktop_title' => 'desktopHeaderTemplate'
        );
        foreach ($designTextFields as $formField => $apiField) {
            if (isset($_POST[$formField])) {
                $val = $_POST[$formField];
                $payload[$apiField] = ($val === '') ? '' : $val;
            }
        }

        if (isset($_POST['config_orientation'])) {
            $payload['orientation'] = intval($_POST['config_orientation']);
        } else {
            $payload['orientation'] = 0;
        }

        $mdmTextFields = array(
            'config_event_receiving_component' => 'eventReceivingComponent',
            'config_wifi_ssid' => 'wifiSSID',
            'config_wifi_password' => 'wifiPassword',
            'config_wifi_security_type' => 'wifiSecurityType',
            'config_qr_parameters' => 'qrParameters',
            'config_allowed_classes' => 'allowedClasses',
            'config_restrictions' => 'restrictions',
            'config_new_server_url' => 'newServerUrl'
        );
        foreach ($mdmTextFields as $formField => $apiField) {
            if (isset($_POST[$formField])) {
                $payload[$apiField] = $_POST[$formField];
            }
        }
        
        $postedMainAppName = isset($_POST['config_main_app']) ? trim($_POST['config_main_app']) : '';
        $postedMainAppId = isset($_POST['config_main_app_id']) ? trim((string)$_POST['config_main_app_id']) : '';
        $postedContentAppName = isset($_POST['config_content_app']) ? trim($_POST['config_content_app']) : '';
        $postedContentAppId = isset($_POST['config_content_app_id']) ? trim((string)$_POST['config_content_app_id']) : '';
        
        $configApps = xmlrpc_get_hmdm_configuration_applications($configId);
        if (is_array($configApps)) {
            // Update app settings from form
            foreach ($configApps as $idx => &$app) {
                if (isset($_POST['app_action_' . $idx])) {
                    $action = intval($_POST['app_action_' . $idx]);
                    
                    // Handle the action value
                    if ($action === 0) {
                        // Delete action - mark for removal and set action=2 (server convention)
                        $app['remove'] = true;
                        $app['action'] = 2;
                        $app['selected'] = true;
                    } elseif ($action === 1) {
                        // Install action
                        $app['remove'] = false;
                        $app['action'] = 1;
                        $app['selected'] = true;
                    } elseif ($action === 2) {
                        $app['remove'] = false;
                        $app['action'] = 0;
                        $app['selected'] = false;
                    }
                }
                
                if (isset($_POST['app_show_icon_' . $idx])) {
                    $app['showIcon'] = (intval($_POST['app_show_icon_' . $idx]) === 1);
                }
                
                if (isset($_POST['app_order_' . $idx])) {
                    $app['screenOrder'] = intval($_POST['app_order_' . $idx]);
                }

                if (isset($_POST['app_permissions_' . $idx])) {
                    $permsVal = $_POST['app_permissions_' . $idx];
                    $app['permissions'] = ($permsVal === '') ? null : $permsVal;
                }

                if (isset($_POST['app_usedversionid_' . $idx])) {
                    $vid = intval($_POST['app_usedversionid_' . $idx]);
                    if ($vid > 0) {
                        $app['usedVersionId'] = $vid;
                        $app['latestVersion'] = $vid;
                    }
                }

                if (isset($_POST['app_skipversion_' . $idx])) {
                    $app['skipVersion'] = (bool)intval($_POST['app_skipversion_' . $idx]);
                }
            }
            unset($app);
            
            $payload['applications'] = array_filter($configApps, function($app) {
                return isset($app['selected']) && $app['selected'];
            });
            $payload['applications'] = array_values($payload['applications']);

            $idNameMap = array();
            foreach ($payload['applications'] as $app) {
                if (isset($app['latestVersion'])) {
                    $idNameMap[(string)$app['latestVersion']] = $app['name'];
                }
                if (isset($app['id'])) {
                    $idNameMap[(string)$app['id']] = $app['name'];
                }
            }

            if ($postedMainAppId !== '') {
                if ($postedMainAppName === '' || !isset($idNameMap[$postedMainAppId]) || $idNameMap[$postedMainAppId] !== $postedMainAppName) {
                    $payload['mainAppId'] = null;
                } else {
                    $payload['mainAppId'] = intval($postedMainAppId);
                }
            } else {
                $payload['mainAppId'] = null;
            }

            if ($postedContentAppId !== '') {
                if ($postedContentAppName === '' || !isset($idNameMap[$postedContentAppId]) || $idNameMap[$postedContentAppId] !== $postedContentAppName) {
                    $payload['contentAppId'] = null;
                } else {
                    $payload['contentAppId'] = intval($postedContentAppId);
                }
            } else {
                $payload['contentAppId'] = null;
            }
        }
        
        // Process files
        $allFiles = xmlrpc_get_hmdm_files();
        if (is_array($allFiles)) {
            $newConfigFiles = array();
            foreach ($allFiles as $idx => $file) {
                $fileId = isset($file['id']) ? $file['id'] : null;
                if ($fileId === null) continue;
                
                // Get the action from POST (1=Include, 0=Exclude, 2=Remove)
                $fileAction = isset($_POST['file_action_' . $idx]) ? intval($_POST['file_action_' . $idx]) : 0;
                
                if ($fileAction === 1) {
                    // Include: add file without remove flag
                    $newConfigFiles[] = array(
                        'fileId' => $fileId,
                        'remove' => false
                    );
                } elseif ($fileAction === 2) {
                    $newConfigFiles[] = array(
                        'fileId' => $fileId,
                        'remove' => true
                    );
                }
            }
            
            $payload['files'] = $newConfigFiles;
        }
        
        // process app settings
        $configAppSettings = isset($config['applicationSettings']) && is_array($config['applicationSettings']) ? $config['applicationSettings'] : array();
        $newAppSettings = array();
        foreach ($configAppSettings as $idx => $setting) {
            $removeField = 'appsetting_remove_' . $idx;
            if (!isset($_POST[$removeField]) || $_POST[$removeField] != '1') {
                $dataField = 'appsetting_data_' . $idx;
                if (isset($_POST[$dataField])) {
                    $updatedSetting = json_decode($_POST[$dataField], true);
                    if ($updatedSetting && is_array($updatedSetting)) {
                        $newAppSettings[] = $updatedSetting;
                    } else {
                        $newAppSettings[] = $setting;
                    }
                } else {
                    $newAppSettings[] = $setting;
                }
            }
        }
        
        foreach ($_POST as $key => $value) {
            if (preg_match('/^appsetting_new_appid_(\d+)$/', $key, $matches)) {
                $idx = $matches[1];
                $appId = isset($_POST['appsetting_new_appid_' . $idx]) ? intval($_POST['appsetting_new_appid_' . $idx]) : null;
                $appName = isset($_POST['appsetting_new_appname_' . $idx]) ? $_POST['appsetting_new_appname_' . $idx] : '';
                $appPkg = isset($_POST['appsetting_new_apppkg_' . $idx]) ? $_POST['appsetting_new_apppkg_' . $idx] : '';
                $settingName = isset($_POST['appsetting_new_name_' . $idx]) ? $_POST['appsetting_new_name_' . $idx] : '';
                $settingValue = isset($_POST['appsetting_new_value_' . $idx]) ? $_POST['appsetting_new_value_' . $idx] : '';
                $settingComment = isset($_POST['appsetting_new_comment_' . $idx]) ? $_POST['appsetting_new_comment_' . $idx] : '';
                $lastUpdate = isset($_POST['appsetting_new_lastupdate_' . $idx]) ? intval($_POST['appsetting_new_lastupdate_' . $idx]) : 0;
                
                if ($appId && $settingName) {
                    $newAppSettings[] = array(
                        'type' => 'STRING',
                        'name' => $settingName,
                        'value' => $settingValue,
                        'comment' => $settingComment,
                        'applicationPkg' => $appPkg,
                        'applicationName' => $appName,
                        'applicationId' => $appId,
                        'lastUpdate' => $lastUpdate,
                        'tempId' => $lastUpdate + 1
                    );
                }
            }
        }
        
        $payload['applicationSettings'] = $newAppSettings;
        
        $result = xmlrpc_update_hmdm_configuration($payload);
        
        if ($result !== null && $result !== false) {
            $notifyMessage = _T("Configuration saved successfully", "mobile");
            $config = xmlrpc_get_hmdm_configuration_by_id($configId);
            if (isset($_POST['bsaveexit'])) {
                header("Location: " . urlStrRedirect("mobile/mobile/configurations", array("saved" => "1")));
                exit;
            }
        } else {
            if (isset($_POST['bsaveexit'])) {
                header("Location: " . urlStrRedirect("mobile/mobile/configurations", array("error" => "1")));
                exit;
            }
            $notifyError = _T("Failed to save configuration", "mobile");
        }
    }
}

$p = new PageGenerator(sprintf(_T("Configuration: %s", "mobile"), htmlspecialchars($configName)));
$p->setSideMenu($sidemenu);
$p->display();

?>

<?php if (!empty($notifyMessage)) { new NotifyWidgetSuccess($notifyMessage); } ?>
<?php if (!empty($notifyError)) { new NotifyWidgetFailure($notifyError); } ?>

<style>
.hidden-row {
    display: none !important;
}
</style>

<div class="tabselector">
    <ul>
        <li class="tabactive"><a href="#" data-tab="common"><?php echo _T("Common settings", "mobile"); ?></a></li>
        <li><a href="#" data-tab="design"><?php echo _T("Design settings", "mobile"); ?></a></li>
        <li><a href="#" data-tab="apps"><?php echo _T("Applications", "mobile"); ?></a></li>
        <li><a href="#" data-tab="mdm"><?php echo _T("MDM Settings", "mobile"); ?></a></li>
        <li><a href="#" data-tab="appsettings"><?php echo _T("Application settings", "mobile"); ?></a></li>
        <li><a href="#" data-tab="files"><?php echo _T("Files", "mobile"); ?></a></li>
    </ul>
</div>

<?php
$form = new Form();

$form->push(new Div(array('id' => 'tab-common', 'data-panel' => 'common')));
$form->push(new Table());

$form->add(new TrFormElement(
    _T("Name", "mobile"),
    new InputTpl("config_name", '/^.{1,255}$/', isset($config['name']) ? $config['name'] : '')
), array_merge(array("value" => isset($config['name']) ? $config['name'] : ''), array('placeholder' => _T("Enter the configuration name", "mobile"))));

$descTpl = new TextareaTpl("config_description");
$descTpl->setRows(4);
$form->add(new TrFormElement(
    _T("Description", "mobile"),
    $descTpl
), array_merge(array("value" => isset($config['description']) ? $config['description'] : ''), array('placeholder' => _T("Enter the configuration description", "mobile"))));

$passwordTpl = new InputTpl("config_password", '/^.+$/', isset($config['password']) ? $config['password'] : '');
$passwordTpl->fieldType = "password";
$form->add(new TrFormElement(
    _T("Unlock password", "mobile"),
    $passwordTpl
), array_merge(array("value" => isset($config['password']) ? $config['password'] : ''), array('placeholder' => _T("Enter the device unlock password", "mobile"))));

$locationTpl = new SelectItem("config_location_tracking");
$locationTpl->setElements(array(
    _T("No active tracking (use third-party app location data)", "mobile"),
    _T("Track location by GPS", "mobile"),
    _T("Track location by Wi-Fi (Google services must be enabled)", "mobile")
));
$locationTpl->setElementsVal(array("DONOTTRACK", "GPS", "WIFI"));
$locationTpl->setSelected(isset($config['requestUpdates']) ? $config['requestUpdates'] : 'DONOTTRACK');
$form->add(new TrFormElement(
    _T("Location Tracking", "mobile"),
    $locationTpl
));

$permissionsTpl = new SelectItem("config_app_permissions");
$permissionsTpl->setElements(array(
    _T("Auto-grant all permissions", "mobile"),
    _T("Auto-grant all, ask user for the location permission", "mobile"),
    _T("Auto-grant all, do not grant the location permission", "mobile"),
    _T("Ask user for all permissions", "mobile"),
    _T("Per-app permissions (configure per app)", "mobile")
));
$permissionsTpl->setElementsVal(array("GRANTALL", "ASKLOCATION", "DENYLOCATION", "ASKALL", "PERAPP"));
$permissionsTpl->setSelected(isset($config['appPermissions']) ? $config['appPermissions'] : 'GRANTALL');
$form->add(new TrFormElement(
    _T("Permissions for other apps", "mobile"),
    $permissionsTpl
));

$pushTpl = new SelectItem("config_push_options");
$pushTpl->setElements(array(
    _T("MQTT protocol", "mobile"),
    _T("HTTP polling", "mobile")
));
$pushTpl->setElementsVal(array("mqttAlarm", "polling"));
$pushTpl->setSelected(isset($config['pushOptions']) ? $config['pushOptions'] : 'mqttAlarm');
$form->add(new TrFormElement(
    _T("Push notifications", "mobile"),
    $pushTpl
));

$keepaliveTpl = new SelectItem("config_keepalive_time");
$keepaliveTpl->setElements(array(
    _T("1 minute", "mobile"),
    _T("2 minutes", "mobile"),
    _T("3 minutes", "mobile"),
    _T("5 minutes", "mobile"),
    _T("10 minutes", "mobile"),
    _T("15 minutes", "mobile")
));
$keepaliveTpl->setElementsVal(array("60", "120", "180", "300", "600", "900"));
$keepaliveTpl->setSelected(isset($config['keepaliveTime']) ? $config['keepaliveTime'] : '60');
$form->add(new TrFormElement(
    _T("Keep-Alive time", "mobile"),
    $keepaliveTpl,
    array(
        "class" => "keepalive-row",
        "style" => "display:none;"
    )
));

$gpsTpl = new RadioTpl("config_gps");
$gpsTpl->setChoices(array(_T("Any", "mobile"), _T("Disabled", "mobile"), _T("Enabled", "mobile")));
$gpsTpl->setValues(array("", "0", "1"));
$gpsVal = array_key_exists('gps', $config) ? $config['gps'] : null;
$gpsTpl->setSelected(($gpsVal === null || $gpsVal === '') ? '' : ($gpsVal ? '1' : '0'));
$form->add(new TrFormElement(
    _T("GPS", "mobile"),
    $gpsTpl
));

$bluetoothTpl = new RadioTpl("config_bluetooth");
$bluetoothTpl->setChoices(array(_T("Any", "mobile"), _T("Disabled", "mobile"), _T("Enabled", "mobile")));
$bluetoothTpl->setValues(array("", "0", "1"));
$btVal = array_key_exists('bluetooth', $config) ? $config['bluetooth'] : null;
$bluetoothTpl->setSelected(($btVal === null || $btVal === '') ? '' : ($btVal ? '1' : '0'));
$form->add(new TrFormElement(
    _T("Bluetooth", "mobile"),
    $bluetoothTpl
));

$wifiTpl = new RadioTpl("config_wifi");
$wifiTpl->setChoices(array(_T("Any", "mobile"), _T("Disabled", "mobile"), _T("Enabled", "mobile")));
$wifiTpl->setValues(array("", "0", "1"));
$wifiVal = array_key_exists('wifi', $config) ? $config['wifi'] : null;
$wifiTpl->setSelected(($wifiVal === null || $wifiVal === '') ? '' : ($wifiVal ? '1' : '0'));
$form->add(new TrFormElement(
    _T("Wi-Fi", "mobile"),
    $wifiTpl
));

$mobiledataTpl = new RadioTpl("config_mobile_data");
$mobiledataTpl->setChoices(array(_T("Any", "mobile"), _T("Disabled", "mobile"), _T("Enabled", "mobile")));
$mobiledataTpl->setValues(array("", "0", "1"));
$mdVal = array_key_exists('mobileData', $config) ? $config['mobileData'] : null;
$mobiledataTpl->setSelected(($mdVal === null || $mdVal === '') ? '' : ($mdVal ? '1' : '0'));
$form->add(new TrFormElement(
    _T("Mobile data", "mobile"),
    $mobiledataTpl
));

$form->add(new TrFormElement(
    _T("Block USB storage", "mobile"),
    new CheckboxTpl("config_usb_storage")
), array("value" => isset($config['usbStorage']) && $config['usbStorage'] ? 'checked' : ''));

$brightnessTpl = new RadioTpl("config_brightness");
$brightnessTpl->setChoices(array(_T("None", "mobile"), _T("Value", "mobile"), _T("Auto", "mobile")));
$brightnessTpl->setValues(array("", "0", "1"));
$brightnessMode = '';
if (array_key_exists('autoBrightness', $config)) {
    $autoBrightness = $config['autoBrightness'];
    if ($autoBrightness === null || $autoBrightness === '' || $autoBrightness === 'null') {
        $brightnessMode = '';
    } elseif ($autoBrightness) {
        $brightnessMode = '1';
    } else {
        $brightnessMode = '0';
    }
}
$brightnessTpl->setSelected($brightnessMode);
$brightnessValue = isset($config['brightness']) ? (string)$config['brightness'] : '128';
$brightnessSliderTpl = new InputTpl("config_brightness_value", '/^\\d+$/', $brightnessValue);
$brightnessSliderTpl->fieldType = "range";
$brightnessSliderTpl->setAttributCustom(' min="0" max="255" step="1" oninput="document.getElementById(\'brightness_value_display\').textContent=this.value"');
$brightnessField = new multifieldTpl(array(
    $brightnessTpl,
    $brightnessSliderTpl,
    new TextTpl('<span id="brightness_value_display">' . $brightnessValue . '</span>')
));
$form->add(new TrFormElement(
    _T("Manage brightness", "mobile"),
    $brightnessField,
    array("separator" => ' &nbsp; ')
));

$form->add(new TrFormElement(
    _T("Manage screen timeout", "mobile"),
    new CheckboxTpl("config_manage_timeout")
), array("value" => isset($config['manageTimeout']) && $config['manageTimeout'] ? 'checked' : ''));
$timeoutDefault = isset($config['timeout']) ? (string)$config['timeout'] : '';
$timeoutTpl = new IntegerTpl("config_timeout", '/^\\d+$/');
$timeoutTpl->defaultValue = $timeoutDefault;
$timeoutTpl->setAttributCustom(' data-default-timeout="' . $timeoutDefault . '"');
$form->add(new TrFormElement(
    _T("Screen timeout (s)", "mobile"),
    $timeoutTpl,
    array(
        "value" => isset($config['timeout']) ? (string)$config['timeout'] : '',
        "class" => "timeout-row",
        "style" => "display:none;"
    )
));

$form->add(new TrFormElement(
    _T("Lock volume", "mobile"),
    new CheckboxTpl("config_lock_volume")
), array("value" => isset($config['lockVolume']) && $config['lockVolume'] ? 'checked' : ''));

$form->add(new TrFormElement(
    _T("Manage volume", "mobile"),
    new CheckboxTpl("config_manage_volume")
), array("value" => isset($config['manageVolume']) && $config['manageVolume'] ? 'checked' : ''));
$volumeTpl = new InputTpl("config_volume");
$volumeTpl->fieldType = "range";
$volumeTpl->defaultValue = isset($config['volume']) ? (string)$config['volume'] : '50';
$volumeTpl->setAttributCustom(' min="0" max="100" step="1" oninput="document.getElementById(\'volume_value\').textContent=this.value"');
$volumeDisplay = '<span id="volume_value">' . (isset($config['volume']) ? (string)$config['volume'] : '50') . '</span>';
$form->add(new TrFormElement(
    _T("Volume (0-100)", "mobile"),
    new multifieldTpl(array($volumeTpl, new TextTpl($volumeDisplay))),
    array(
        "value" => array(isset($config['volume']) ? (string)$config['volume'] : '50', ''),
        "separator" => ' &nbsp; ',
        "class" => "volume-row",
        "style" => "display:none;"
    )
));

$timezoneTpl = new SelectItem("config_timezone_mode");
$timezoneTpl->setElements(array(
    _T("Do not manage", "mobile"),
    _T("Auto", "mobile"),
    _T("Manual", "mobile")
));
$timezoneTpl->setElementsVal(array("default", "auto", "manual"));
$form->add(new TrFormElement(
    _T("Manage time zone", "mobile"),
    $timezoneTpl
));
$selectedTimeZoneMode = 'default';
if (isset($config['timeZoneMode']) && $config['timeZoneMode'] !== '') {
    $selectedTimeZoneMode = $config['timeZoneMode'];
} elseif (isset($config['timeZone'])) {
    if ($config['timeZone'] === 'auto') {
        $selectedTimeZoneMode = 'auto';
    } elseif ($config['timeZone'] !== '') {
        $selectedTimeZoneMode = 'manual';
    }
}
$timezoneTpl->setSelected($selectedTimeZoneMode);
$timeZoneValue = (isset($config['timeZone']) && $config['timeZone'] !== 'auto') ? $config['timeZone'] : '';
$form->add(new TrFormElement(
    _T("Time Zone", "mobile"),
    new InputTpl("config_time_zone", '/^.+$/', $timeZoneValue),
    array(
        "value" => $timeZoneValue,
        "class" => "timezone-row",
        "style" => "display:none;"
    )
));

$systemupdateTpl = new RadioTpl("config_system_update");
$systemupdateTpl->setChoices(array(
    _T("Default", "mobile"),
    _T("Immediately", "mobile"),
    _T("Scheduled", "mobile"),
    _T("Postponed", "mobile")
));
$systemupdateTpl->setValues(array("0", "1", "2", "3"));
$systemupdateTpl->setSelected(isset($config['systemUpdateType']) ? (string)$config['systemUpdateType'] : '0');
$form->add(new TrFormElement(
    _T("System Update", "mobile"),
    $systemupdateTpl
));

$sysUpdateFromTpl = new InputTpl("config_system_update_from", '/^.*$/', isset($config['systemUpdateFrom']) ? $config['systemUpdateFrom'] : '');
$sysUpdateFromTpl->fieldType = "time";
$sysUpdateFromTpl->setSize(6);
$sysUpdateToTpl = new InputTpl("config_system_update_to", '/^.*$/', isset($config['systemUpdateTo']) ? $config['systemUpdateTo'] : '');
$sysUpdateToTpl->fieldType = "time";
$sysUpdateToTpl->setSize(6);
$sysUpdateWindowTpl = new multifieldTpl(array($sysUpdateFromTpl, $sysUpdateToTpl));
$form->add(new TrFormElement(
    _T("System update window (From / To)", "mobile"),
    $sysUpdateWindowTpl,
    array(
        "value" => array(
            isset($config['systemUpdateFrom']) ? $config['systemUpdateFrom'] : '',
            isset($config['systemUpdateTo']) ? $config['systemUpdateTo'] : ''
        ),
        "separator" => ' &nbsp;–&nbsp; ',
        "class" => "system-update-row",
        "style" => "display:none;"
    )
));

$form->add(new TrFormElement(
    _T("Schedule app update", "mobile"),
    new CheckboxTpl("config_schedule_app_update")
), array("value" => isset($config['scheduleAppUpdate']) && $config['scheduleAppUpdate'] ? 'checked' : ''));

$appUpdateFromTpl = new InputTpl("config_app_update_from", '/^.*$/', isset($config['appUpdateFrom']) ? $config['appUpdateFrom'] : '');
$appUpdateFromTpl->fieldType = "time";
$appUpdateFromTpl->setSize(6);
$appUpdateToTpl   = new InputTpl("config_app_update_to", '/^.*$/', isset($config['appUpdateTo']) ? $config['appUpdateTo'] : '');
$appUpdateToTpl->fieldType = "time";
$appUpdateToTpl->setSize(6);
$appUpdateWindowTpl = new multifieldTpl(array($appUpdateFromTpl, $appUpdateToTpl));
$form->add(new TrFormElement(
    _T("App update window (From / To)", "mobile"),
    $appUpdateWindowTpl,
    array(
        "value" => array(
            isset($config['appUpdateFrom']) ? $config['appUpdateFrom'] : '',
            isset($config['appUpdateTo']) ? $config['appUpdateTo'] : ''
        ),
        "separator" => ' &nbsp;–&nbsp; ',
        "class" => "app-update-row",
        "style" => "display:none;"
    )
));

$downloadTpl = new SelectItem("config_download_updates");
$downloadTpl->setElements(array(
    _T("Without limits", "mobile"),
    _T("3 attempts in the mobile network", "mobile"),
    _T("By WiFi only", "mobile")
));
$downloadTpl->setElementsVal(array("UNLIMITED", "LIMITED", "WIFI"));
$form->add(new TrFormElement(
    _T("Download content", "mobile"),
    $downloadTpl
));
$downloadTpl->setSelected(isset($config['downloadUpdates']) ? $config['downloadUpdates'] : 'UNLIMITED');

$passwordmodeTpl = new SelectItem("config_password_mode");
$passwordmodeTpl->setElements(array(
    _T("None", "mobile"),
    _T("Password presents", "mobile"),
    _T("Easy (at least 6 symbols)", "mobile"),
    _T("Moderate (8+ symbols, letters and digits)", "mobile"),
    _T("Strong (8+, upper & lowercase, digits, signs)", "mobile")
));
$passwordmodeTpl->setElementsVal(array("any", "present", "easy", "moderate", "strong"));
$form->add(new TrFormElement(
    _T("Password requirements", "mobile"),
    $passwordmodeTpl
));
$passwordmodeTpl->setSelected(isset($config['passwordMode']) ? $config['passwordMode'] : 'any');

$form->add(new TrFormElement(
    _T("WiFi settings on connection error", "mobile"),
    new CheckboxTpl("config_show_wifi")
), array("value" => isset($config['showWifi']) && $config['showWifi'] ? 'checked' : ''));

$form->add(new TrFormElement(
    _T("Background mode", "mobile"),
    new CheckboxTpl("config_run_default_launcher"),
    array("tooltip" => _T("Do not replace a system launcher, only run background MDM services. Not recommended with the kiosk mode.", "mobile"))
), array("value" => isset($config['runDefaultLauncher']) && $config['runDefaultLauncher'] ? 'checked' : ''));

$form->add(new TrFormElement(
    _T("Disable screen capture", "mobile"),
    new CheckboxTpl("config_disable_screenshots")
), array("value" => isset($config['disableScreenshots']) && $config['disableScreenshots'] ? 'checked' : ''));

$form->add(new TrFormElement(
    _T("Autostart apps in foreground", "mobile"),
    new CheckboxTpl("config_autostart_foreground")
), array("value" => isset($config['autostartForeground']) && $config['autostartForeground'] ? 'checked' : ''));

$form->pop(); // end Common table
$form->pop(); // end Common div

$form->addButton('bsave', _T('Save', 'mobile'), 'btnPrimary');
$form->addButton('bsaveexit', _T('Save and exit', 'mobile'), 'btnPrimary');
$form->addButton('bcancel', _T('Cancel', 'mobile'), 'btnSecondary');

$form->push(new Div(array('id' => 'tab-design', 'data-panel' => 'design', 'style' => 'display:none;')));
$form->push(new Table());

// DESIGN SETTINGS

$form->add(new TrFormElement(
    _T("Use default design", "mobile"),
    new CheckboxTpl("config_use_default_design")
), array("value" => isset($config['useDefaultDesignSettings']) && $config['useDefaultDesignSettings'] ? 'checked' : ''));

$bgColorTpl = new InputTpl("config_background_color", '/^.{0,50}$/', isset($config['backgroundColor']) ? $config['backgroundColor'] : '');
$bgColorTpl->setAttributCustom('data-color-picker="true"');
$form->add(new TrFormElement(
    _T("Background color", "mobile"),
    $bgColorTpl,
    array("class" => "design-field")
), array("value" => isset($config['backgroundColor']) ? $config['backgroundColor'] : ''));

$textColorTpl = new InputTpl("config_text_color", '/^.{0,50}$/', isset($config['textColor']) ? $config['textColor'] : '');
$textColorTpl->setAttributCustom('data-color-picker="true"');
$form->add(new TrFormElement(
    _T("Application names color", "mobile"),
    $textColorTpl,
    array("class" => "design-field")
), array("value" => isset($config['textColor']) ? $config['textColor'] : ''));

$form->add(new TrFormElement(
    _T("Background image URL", "mobile"),
    new InputTpl("config_background_image_url", '/^.{0,512}$/', isset($config['backgroundImageUrl']) ? $config['backgroundImageUrl'] : ''),
    array("class" => "design-field")
), array("value" => isset($config['backgroundImageUrl']) ? $config['backgroundImageUrl'] : ''));

$iconSizeTpl = new SelectItem("config_icon_size");
$iconSizeTpl->setElements(array(
    _T("Small", "mobile"),
    _T("Normal (+20%)", "mobile"),
    _T("Large (+40%)", "mobile")
));
$iconSizeTpl->setElementsVal(array("SMALL", "MEDIUM", "LARGE"));
$iconSizeVal = isset($config['iconSize']) ? strtoupper($config['iconSize']) : 'MEDIUM';
$iconSizeTpl->setSelected($iconSizeVal);
$form->add(new TrFormElement(
    _T("Icon size", "mobile"),
    $iconSizeTpl,
    array("class" => "design-field")
));

$desktopTitleModeTpl = new SelectItem("config_desktop_title_mode");
$desktopTitleModeTpl->setElements(array(
    _T("No", "mobile"),
    _T("Device ID", "mobile"),
    _T("Description", "mobile"),
    _T("Custom template", "mobile")
));
$desktopTitleModeTpl->setElementsVal(array("NONE", "DEVICE_ID", "DESCRIPTION", "TEMPLATE"));
$headerModeVal = isset($config['desktopHeader']) ? $config['desktopHeader'] : 'NONE';
$allowedHeaderVals = array("NONE", "DEVICE_ID", "DESCRIPTION", "TEMPLATE");
if (!in_array($headerModeVal, $allowedHeaderVals, true)) { $headerModeVal = 'NONE'; }
$desktopTitleModeTpl->setSelected($headerModeVal);
$form->add(new TrFormElement(
    _T("Desktop title", "mobile"),
    $desktopTitleModeTpl,
    array("class" => "design-field")
));

$form->add(new TrFormElement(
    _T("Title template", "mobile"),
    new InputTpl("config_desktop_title", '/^.{0,255}$/', isset($config['desktopHeaderTemplate']) ? $config['desktopHeaderTemplate'] : ''),
    array(
        "class" => "design-field desktop-title-row",
        "tooltip" => _T("Use variables deviceId, description, custom1, custom2, custom3", "mobile")
    )
), array_merge(
    array("value" => isset($config['desktopHeaderTemplate']) ? $config['desktopHeaderTemplate'] : ''),
    array('placeholder' => _T('Use variables deviceId, description...', 'mobile'))
));

$orientationTpl = new SelectItem("config_orientation");
$orientationTpl->setElements(array(
    _T("Any", "mobile"),
    _T("Portrait", "mobile"),
    _T("Landscape", "mobile")
));
$orientationTpl->setElementsVal(array("0", "1", "2"));
$orientationTpl->setSelected(isset($config['orientation']) ? (string)$config['orientation'] : '0');
$form->add(new TrFormElement(
    _T("Lock orientation", "mobile"),
    $orientationTpl
));

$form->add(new TrFormElement(
    _T("Display time and battery state", "mobile"),
    new CheckboxTpl("config_display_status")
), array("value" => isset($config['displayStatus']) && $config['displayStatus'] ? 'checked' : ''));

$form->pop(); // end Design table
$form->pop(); // end Design div

$form->push(new Div(array('id' => 'tab-apps', 'data-panel' => 'apps', 'style' => 'display:none;')));

ob_start();
?>
<div id="tab-table-apps-filters" class="searchbox" style="margin-bottom: 12px;">
    <div id="searchBest">
        <span class="searchfield">
            <select id="app_sort_by" name="app_sort_by" class="searchfieldreal noborder">
                <option value="pkg" selected><?php echo _T("By ID", "mobile"); ?></option>
                <option value="name"><?php echo _T("By name", "mobile"); ?></option>
            </select>
        </span>
        <span class="searchfield">
            <select id="app_system_filter" name="app_system_filter" class="searchfieldreal noborder">
                <option value="user" selected><?php echo _T("User apps only", "mobile"); ?></option>
                <option value="all"><?php echo _T("All apps", "mobile"); ?></option>
            </select>
        </span>
        <span class="searchfield">
            <input type="text" id="app_search_filter" name="app_search_filter" class="searchfieldreal" placeholder="<?php echo _T("Search for an application", "mobile"); ?>" />
            <button type="button" class="search-clear" aria-label="<?php echo _T('Clear search', 'base'); ?>"
                            onclick="jQuery('#app_search_filter').val(''); jQuery('#app_search_filter').trigger('input');"></button>
        </span>
        <button onclick="jQuery('#app_search_filter').trigger('input'); return false;"><?php echo _T("Search", "glpi");?></button>
        <span class="loader" aria-hidden="true"></span>
    </div>
</div>
<?php
$filtersHtml = ob_get_clean();
$form->push(new Table());
$form->add(new TrFormElementcollapse(new textTpl($filtersHtml)));
$form->pop();

$configApps = xmlrpc_get_hmdm_configuration_applications($configId);
if (!is_array($configApps)) { $configApps = array(); }
ob_start();
?>
<table id="tab-table-apps-results" class="listinfos" style="width:100%;margin-bottom:12px;">
    <thead>
        <tr>
            <th><?php echo _T("Application Name", "mobile"); ?></th>
            <th><?php echo _T("Version", "mobile"); ?></th>
            <th><?php echo _T("Actions", "mobile"); ?></th>
            <th><?php echo _T("Icon", "mobile"); ?></th>
            <th><?php echo _T("Order", "mobile"); ?></th>
            <th class="col-app-permissions" style="display:none;"><?php echo _T("Permissions", "mobile"); ?></th>
        </tr>
    </thead>
    <tbody id="app_table_body">
        <?php foreach ($configApps as $idx => $app):
                $appId = isset($app['latestVersion']) ? $app['latestVersion'] : (isset($app['id']) ? $app['id'] : '');
                $appRealId = isset($app['id']) ? $app['id'] : '';
                $appName = isset($app['name']) ? $app['name'] : '';
                $appPkg = isset($app['pkg']) ? $app['pkg'] : '';
                $appVersion = isset($app['version']) ? $app['version'] : '';
                $appLatestVersionText = isset($app['latestVersionText']) ? $app['latestVersionText'] : $appVersion;
                $appUsedVersionId = isset($app['usedVersionId']) ? (int)$app['usedVersionId'] : (isset($app['latestVersion']) ? (int)$app['latestVersion'] : 0);
                $appLatestVersionId = isset($app['latestVersion']) ? (int)$app['latestVersion'] : $appUsedVersionId;
                $appOutdated = isset($app['outdated']) && $app['outdated'];
                $appSkipVersion = isset($app['skipVersion']) && $app['skipVersion'];
                $appSystem = isset($app['system']) && $app['system'];
                $appSelected = isset($app['selected']) && $app['selected'];
                if (isset($app['remove']) && $app['remove']) {
                    $appAction = 0;
                } elseif (isset($app['action']) && (int)$app['action'] === 1) {
                    $appAction = 1;
                } else {
                    $appAction = 2;
                }
                $appShowIcon = isset($app['showIcon']) ? $app['showIcon'] : true;
                $appOrder = isset($app['screenOrder']) ? (int)$app['screenOrder'] : 0;
                $appPermissions = isset($app['permissions']) ? $app['permissions'] : '';
                $rowStyle = 'border: 1px solid #ddd;';
                $initialDisplay = $appSelected ? 'table-row' : 'none';
        ?>
        <tr class="app-row"
            data-app-id="<?php echo htmlspecialchars($appId); ?>"
            data-app-real-id="<?php echo htmlspecialchars($appRealId); ?>"
            data-app-name="<?php echo htmlspecialchars($appName); ?>"
            data-app-pkg="<?php echo htmlspecialchars($appPkg); ?>"
            data-is-system="<?php echo ($appSystem ? '1' : '0'); ?>"
            data-idx="<?php echo $idx; ?>"
            data-saved-version-id="<?php echo $appUsedVersionId; ?>"
            data-saved-version-str="<?php echo htmlspecialchars($appVersion, ENT_QUOTES); ?>"
            style="display:<?php echo $initialDisplay; ?>;">
            <td>
                <strong class="app-name-text"><?php echo htmlspecialchars($appName); ?></strong>
                <?php if ($appPkg): ?>
                <br><small class="app-pkg-text" style="color:#666;"><?php echo htmlspecialchars($appPkg); ?></small>
                <?php endif; ?>
            </td>
            <td>
                <input type="hidden" name="app_usedversionid_<?php echo $idx; ?>" class="app-usedversionid" value="<?php echo $appUsedVersionId; ?>">
                <input type="hidden" name="app_skipversion_<?php echo $idx; ?>" class="app-skipversion" value="<?php echo ($appSkipVersion ? '1' : '0'); ?>">
                <a href="#" class="app-version-link" title="<?php echo addslashes(_T('Select version', 'mobile')); ?>"><?php echo htmlspecialchars($appVersion); ?></a>
                <?php if ($appOutdated && $appAction === 1): ?>
                <br><small><a href="#" class="app-upgrade-link" data-latest-id="<?php echo $appLatestVersionId; ?>" data-latest-ver="<?php echo htmlspecialchars($appLatestVersionText); ?>" style="color:#e67e22;"><?php echo _T('Update to', 'mobile'); ?> <?php echo htmlspecialchars($appLatestVersionText); ?></a></small>
                <?php endif; ?>
            </td>
            <td>
                <select name="app_action_<?php echo $idx; ?>" class="app-action-select form-control" style="width:100%;">
                    <option value="1"<?php echo ($appAction === 1 ? ' selected' : ''); ?>><?php echo _T("Install", "mobile"); ?></option>
                    <option value="2"<?php echo ($appAction === 2 ? ' selected' : ''); ?>><?php echo _T("Do not install", "mobile"); ?></option>
                    <option value="0"<?php echo ($appAction === 0 ? ' selected' : ''); ?>><?php echo _T("Delete", "mobile"); ?></option>
                </select>
            </td>
            <td style="text-align:center;">
                <select name="app_show_icon_<?php echo $idx; ?>" class="app-icon-select form-control" style="width:100%;<?php echo ($appAction !== 1 ? ' display:none;' : ''); ?>">
                    <option value="1"<?php echo ($appShowIcon ? ' selected' : ''); ?>><?php echo _T("Show", "mobile"); ?></option>
                    <option value="0"<?php echo (!$appShowIcon ? ' selected' : ''); ?>><?php echo _T("Hide", "mobile"); ?></option>
                </select>
            </td>
            <td>
                <input type="number" name="app_order_<?php echo $idx; ?>" class="app-order-input form-control" value="<?php echo $appOrder; ?>" style="width:80px;<?php echo (($appAction !== 1 || !$appShowIcon) ? ' display:none;' : ''); ?>">
            </td>
            <td class="col-app-permissions" style="display:none;">
                <input type="hidden" name="app_permissions_<?php echo $idx; ?>" id="app-permissions-<?php echo $idx; ?>" value="<?php echo htmlspecialchars($appPermissions ?? '', ENT_QUOTES); ?>">
                <button type="button" class="btn btn-default btn-sm open-permissions-popup" data-idx="<?php echo $idx; ?>" data-app-name="<?php echo htmlspecialchars($appName, ENT_QUOTES); ?>"><?php echo _T("Configure", "mobile"); ?></button>
            </td>
        </tr>
        <?php endforeach; ?>
    </tbody>
</table>
<div id="apps-pagination" style="margin-bottom: 12px;"></div>
<?php
$resultsHtml = ob_get_clean();
$form->push(new Table());
$form->add(new TrFormElementcollapse(new textTpl($resultsHtml)));
$form->pop();

$form->pop();

$form->push(new Div(array('id' => 'tab-mdm', 'data-panel' => 'mdm', 'style' => 'display:none;')));
$form->push(new Table());

$form->add(new TrFormElement(
    _T("Kiosk mode", "mobile"),
    new CheckboxTpl("config_kiosk_mode")
), array("value" => isset($config['kioskMode']) && $config['kioskMode'] ? 'checked' : ''));

$allApps = xmlrpc_get_hmdm_configuration_applications($configId);
if (!is_array($allApps)) {
    $allApps = array();
}

$selectedApps = array();
foreach ($allApps as $app) {
    if (isset($app['selected']) && $app['selected']) {
        $selectedApps[] = array(
            'name' => $app['name'],
            'id' => $app['id'],
            'pkg' => isset($app['pkg']) ? $app['pkg'] : '',
            'latestVersion' => isset($app['latestVersion']) ? $app['latestVersion'] : $app['id']
        );
    }
}

$appsJson = json_encode($selectedApps);

$mainAppName = isset($config['mainApp']) ? $config['mainApp'] : '';
$contentAppName = isset($config['contentApp']) ? $config['contentApp'] : '';
if (empty($mainAppName) && isset($config['mainAppId'])) {
    foreach ($selectedApps as $app) {
        if ($app['latestVersion'] == $config['mainAppId'] || $app['id'] == $config['mainAppId']) {
            $mainAppName = $app['name'];
            break;
        }
    }
}
if (empty($contentAppName) && isset($config['contentAppId'])) {
    foreach ($selectedApps as $app) {
        if ($app['latestVersion'] == $config['contentAppId'] || $app['id'] == $config['contentAppId']) {
            $contentAppName = $app['name'];
            break;
        }
    }
}

$form->add(new TrFormElement(
    _T("MDM Application", "mobile"),
    new InputTpl("config_main_app", '/^.{0,512}$/', $mainAppName)
), array_merge(array("value" => $mainAppName), 
    array('placeholder' => _T("Search for an application", 'mobile'), 'autocomplete_data' => $appsJson)));

$mainAppIdTpl = new InputTpl("config_main_app_id", '/^.*$/', isset($config['mainAppId']) ? $config['mainAppId'] : '');
$mainAppIdTpl->setAttributCustom('readonly="readonly"');
$form->add(new TrFormElement(
    _T("MDM Application ID", "mobile"),
    $mainAppIdTpl,
    array("class" => "hidden-row")
), array("value" => isset($config['mainAppId']) ? htmlspecialchars($config['mainAppId']) : ''));

$form->add(new TrFormElement(
    _T("Admin receiver class", "mobile"),
    new InputTpl("config_event_receiving_component", '/^.{0,512}$/', isset($config['eventReceivingComponent']) ? $config['eventReceivingComponent'] : '')
), array_merge(array("value" => isset($config['eventReceivingComponent']) ? $config['eventReceivingComponent'] : ''), 
    array('placeholder' => _T("Should be com.hmdm.launcher.AdminReceiver", 'mobile'))));

$form->add(new TrFormElement(
    _T("Content application", "mobile"),
    new InputTpl("config_content_app", '/^.{0,512}$/', $contentAppName),
    array("class" => "kiosk-checkbox")
), array_merge(array("value" => $contentAppName), 
    array('placeholder' => _T("Search for an application", 'mobile'), 'autocomplete_data' => $appsJson)));

$contentAppIdTpl = new InputTpl("config_content_app_id", '/^.*$/', isset($config['contentAppId']) ? $config['contentAppId'] : '');
$contentAppIdTpl->setAttributCustom('readonly="readonly"');
$form->add(new TrFormElement(
    _T("Content Application ID", "mobile"),
    $contentAppIdTpl,
    array("class" => "hidden-row")
), array("value" => isset($config['contentAppId']) ? htmlspecialchars($config['contentAppId']) : ''));

$form->add(new TrFormElement(
    _T("Enable Home button", "mobile"),
    new CheckboxTpl("config_kiosk_home"),
    array("class" => "kiosk-checkbox")
), array("value" => isset($config['kioskHome']) && $config['kioskHome'] ? 'checked' : ''));

$form->add(new TrFormElement(
    _T("Enable Recents button", "mobile"),
    new CheckboxTpl("config_kiosk_recents"),
    array("class" => "kiosk-checkbox")
), array("value" => isset($config['kioskRecents']) && $config['kioskRecents'] ? 'checked' : ''));

$form->add(new TrFormElement(
    _T("Enable notifications", "mobile"),
    new CheckboxTpl("config_kiosk_notifications"),
    array("class" => "kiosk-checkbox")
), array("value" => isset($config['kioskNotifications']) && $config['kioskNotifications'] ? 'checked' : ''));

$form->add(new TrFormElement(
    _T("Enable status bar info", "mobile"),
    new CheckboxTpl("config_kiosk_system_info"),
    array("class" => "kiosk-checkbox")
), array("value" => isset($config['kioskSystemInfo']) && $config['kioskSystemInfo'] ? 'checked' : ''));

$form->add(new TrFormElement(
    _T("Enable screen lock", "mobile"),
    new CheckboxTpl("config_kiosk_keyguard"),
    array("class" => "kiosk-checkbox")
), array("value" => isset($config['kioskKeyguard']) && $config['kioskKeyguard'] ? 'checked' : ''));

$form->add(new TrFormElement(
    _T("Lock the Power button", "mobile"),
    new CheckboxTpl("config_kiosk_lock_buttons"),
    array("class" => "kiosk-checkbox")
), array("value" => isset($config['kioskLockButtons']) && $config['kioskLockButtons'] ? 'checked' : ''));

$form->add(new TrFormElement(
    _T("Kiosk exit button", "mobile"),
    new CheckboxTpl("config_kiosk_exit"),
    array("class" => "kiosk-checkbox")
), array("value" => isset($config['kioskExit']) && $config['kioskExit'] ? 'checked' : ''));

$form->add(new TrFormElement(
    _T("WiFi SSID", "mobile"),
    new InputTpl("config_wifi_ssid", '/^.{0,512}$/', isset($config['wifiSSID']) ? $config['wifiSSID'] : '')
), array_merge(array("value" => isset($config['wifiSSID']) ? $config['wifiSSID'] : ''), 
    array('placeholder' => _T("Enrollment WiFi SSID - leave empty to enter manually", 'mobile'))));

$form->add(new TrFormElement(
    _T("WiFi password", "mobile"),
    new InputTpl("config_wifi_password", '/^.{0,512}$/', isset($config['wifiPassword']) ? $config['wifiPassword'] : '')
), array_merge(array("value" => isset($config['wifiPassword']) ? $config['wifiPassword'] : ''), 
    array('placeholder' => _T("Enrollment WiFi pass - leave empty to enter manually", 'mobile'))));

$wifiSecTpl = new SelectItem("config_wifi_security_type");
$wifiSecTpl->setElements(array(
    "",
    _T("WPA", "mobile"),
    _T("WEP", "mobile"),
    _T("EAP", "mobile"),
    _T("NONE", "mobile")
));
$wifiSecTpl->setElementsVal(array("", "WPA", "WEP", "EAP", "NONE"));
$wifiSecTpl->setSelected(isset($config['wifiSecurityType']) ? $config['wifiSecurityType'] : '');
$form->add(new TrFormElement(
    _T("WiFi security type", "mobile"),
    $wifiSecTpl,
    array("tooltip" => _T("Notice: these WiFi settings are applied to the initial enrollment only!", "mobile"))
));

$qrParamsTpl = new TextareaTpl("config_qr_parameters");
$qrParamsTpl->setRows(3);
$form->add(new TrFormElement(
    _T("Other QR code entries", "mobile"),
    $qrParamsTpl,
    array("tooltip" => _T("comma-separated entries, e.g.:\n\"android.app.extra.PROVISIONING_LOCALE\": \"de_DE\"", "mobile"))
), array_merge(array("value" => isset($config['qrParameters']) ? $config['qrParameters'] : ''), array('placeholder' => _T("comma-separated entries, e.g.:\n\"android.app.extra.PROVISIONING_LOCALE\": \"de_DE\"", "mobile"))));

$form->add(new TrFormElement(
    _T("Enroll using mobile data", "mobile"),
    new CheckboxTpl("config_mobile_enrollment")
), array("value" => isset($config['mobileEnrollment']) && $config['mobileEnrollment'] ? 'checked' : ''));

$form->add(new TrFormElement(
    _T("Encrypt the device storage", "mobile"),
    new CheckboxTpl("config_encrypt_device")
), array("value" => isset($config['encryptDevice']) && $config['encryptDevice'] ? 'checked' : ''));

$form->add(new TrFormElement(
    _T("Permissive (unlocked) mode", "mobile"),
    new CheckboxTpl("config_permissive"),
    array("class" => "permissive-row")
), array("value" => isset($config['permissive']) && $config['permissive'] ? 'checked' : ''));

$form->add(new TrFormElement(
    _T("Lock safe settings (WiFi, GPS, etc)", "mobile"),
    new CheckboxTpl("config_lock_safe_settings"),
    array("class" => "lock-safe-settings-row")
), array("value" => isset($config['lockSafeSettings']) && $config['lockSafeSettings'] ? 'checked' : ''));

$allowedClassesTpl = new TextareaTpl("config_allowed_classes");
$allowedClassesTpl->setRows(3);
$form->add(new TrFormElement(
    _T("Allowed activities", "mobile"),
    $allowedClassesTpl,
    array(
        "class" => "allowed-classes-row",
        "tooltip" => _T("Comma-separated classes, e.g.: com.android.settings.homepage.SettingsHomepageActivity", "mobile"),
        "style" => (isset($config['kioskMode']) && $config['kioskMode']) ? "display:none;" : ""
    )
), array_merge(array("value" => isset($config['allowedClasses']) ? $config['allowedClasses'] : ''), array('placeholder' => _T("Comma-separated classes, e.g.: com.android.settings.homepage.SettingsHomepageActivity", "mobile"))));

$restrictionsTpl = new TextareaTpl("config_restrictions");
$restrictionsTpl->setRows(3);
$form->add(new TrFormElement(
    _T("Restrictions", "mobile"),
    $restrictionsTpl,
    array(
        "class" => "restrictions-row",
        "tooltip" => _T("MDM restrictions, comma-separated, e.g.: no_sms,no_outgoing_calls,no_usb_file_transfer", "mobile")
    )
), array_merge(array("value" => isset($config['restrictions']) ? $config['restrictions'] : ''), array('placeholder' => _T("MDM restrictions, comma-separated, e.g.: no_sms,no_outgoing_calls,no_usb_file_transfer", "mobile"))));

$form->add(new TrFormElement(
    _T("New server URL", "mobile"),
    new InputTpl("config_new_server_url", '/^.{0,512}$/', isset($config['newServerUrl']) ? $config['newServerUrl'] : ''),
    array("tooltip" => _T("Used for migration to a new MDM server", 'mobile'))
), array_merge(array("value" => isset($config['newServerUrl']) ? $config['newServerUrl'] : ''), 
    array('placeholder' => _T("Used for migration to a new MDM server", 'mobile'))));

if (!empty($configId)) {
    $qrCodeUrl = '';
    if (!empty($config['qrCodeKey']) && !empty($config['eventReceivingComponent'])) {
        $baseUrl = isset($config['baseUrl']) ? $config['baseUrl'] : '';
        if (!empty($baseUrl)) {
            $parsedUrl = parse_url($baseUrl);
            $scheme = isset($parsedUrl['scheme']) ? $parsedUrl['scheme'] : 'http';
            $host = isset($parsedUrl['host']) ? $parsedUrl['host'] : '';
            $path = isset($parsedUrl['path']) ? $parsedUrl['path'] : '';
            if (!empty($host)) {
                $qrCodeUrl = $scheme . '://' . $host . $path . '/#/qr/' . $config['qrCodeKey'] . '/';
            }
        }
    }
    $qrUrlTpl = new InputTpl("config_qr_code_url", '/^.*$/', $qrCodeUrl);
    $qrUrlTpl->setAttributCustom('readonly="readonly"');
    $form->add(new TrFormElement(
        _T("QR code URL", "mobile"),
        $qrUrlTpl
    ), array("value" => $qrCodeUrl));
}

$form->pop(); // end MDM table
$form->pop(); // end MDM div

$form->push(new Div(array('id' => 'tab-appsettings', 'data-panel' => 'appsettings', 'style' => 'display:none;')));

ob_start();
?>
<div style="margin-bottom:8px; text-align:right;">
    <button type="button" id="open_appsetting_modal_btn" class="btnPrimary"><?php echo _T("Add Application Setting", "mobile"); ?></button>
</div>
<div id="tab-table-appsettings-filters" class="searchbox" style="margin-bottom:12px;">
    <div id="searchBest">
        <span class="searchfield">
            <select id="appsetting_column_filter" name="appsetting_column_filter" class="searchfieldreal noborder">
                <option value="all"><?php echo _T("All columns", "mobile"); ?></option>
                <option value="pkg"><?php echo _T("Package ID", "mobile"); ?></option>
                <option value="appname"><?php echo _T("Application Name", "mobile"); ?></option>
                <option value="attribute"><?php echo _T("Attribute", "mobile"); ?></option>
                <option value="value"><?php echo _T("Value", "mobile"); ?></option>
                <option value="comment"><?php echo _T("Comment", "mobile"); ?></option>
            </select>
        </span>
        <span class="searchfield">
            <input type="text" id="appsetting_search_filter" name="appsetting_search_filter" class="searchfieldreal" placeholder="<?php echo _T("Search application settings", "mobile"); ?>" />
            <button type="button" class="search-clear" aria-label="<?php echo _T('Clear search', 'base'); ?>"
                            onclick="jQuery('#appsetting_search_filter').val(''); jQuery('#appsetting_search_filter').trigger('input');"></button>
        </span>
        <button onclick="jQuery('#appsetting_search_filter').trigger('input'); return false;"><?php echo _T("Search", "glpi");?></button>
        <span class="loader" aria-hidden="true"></span>
    </div>
</div>

<!-- Modal overlay -->
<div id="appsetting-modal" style="display:none; position:fixed; top:0; left:0; width:100%; height:100%; background:rgba(0,0,0,0.5); z-index:9999; overflow-y:auto;">
    <div style="background:#fff; width:560px; margin:60px auto 40px; border-radius:6px; overflow:hidden; box-shadow:0 8px 32px rgba(0,0,0,0.25);">
        <div style="background:#25607d; padding:16px 24px; display:flex; align-items:center; justify-content:space-between;">
            <span id="appsetting_modal_title" style="color:#fff; font-size:1.15em; font-weight:600;"><?php echo _T("Add Application Setting", "mobile"); ?></span>
            <button type="button" id="close_appsetting_modal_btn" style="background:none; border:none; color:#fff; font-size:1.3em; line-height:1; cursor:pointer; padding:0 2px; opacity:0.85;">&times;</button>
        </div>
        <div style="padding:24px;">
            <table style="width:100%; border-collapse:collapse;">
                <tr>
                    <td style="width:38%; padding:6px 0; font-weight:bold; vertical-align:top;"><?php echo _T("Application", "mobile"); ?> *</td>
                    <td style="padding:6px 0;">
                        <div style="position:relative;">
                            <input type="text" id="appsetting_app_name" name="appsetting_app_name"
                                   placeholder="<?php echo _T("Search for an application", "mobile"); ?>"
                                   style="width:100%; padding:5px; box-sizing:border-box;" />
                            <input type="hidden" id="appsetting_app_id" name="appsetting_app_id" />
                            <input type="hidden" id="appsetting_app_pkg" name="appsetting_app_pkg" />
                        </div>
                    </td>
                </tr>
                <tr>
                    <td style="padding:6px 0; font-weight:bold;"><?php echo _T("Attribute", "mobile"); ?> *</td>
                    <td style="padding:6px 0;">
                        <input type="text" id="appsetting_name" name="appsetting_name"
                               placeholder="<?php echo _T("Attribute name", "mobile"); ?>"
                               style="width:100%; padding:5px; box-sizing:border-box;" />
                    </td>
                </tr>
                <tr>
                    <td style="padding:6px 0; font-weight:bold; vertical-align:top;"><?php echo _T("Value", "mobile"); ?></td>
                    <td style="padding:6px 0;">
                        <textarea id="appsetting_value" name="appsetting_value"
                                  placeholder="<?php echo _T("Attribute value", "mobile"); ?>"
                                  style="width:100%; padding:5px; box-sizing:border-box; min-height:80px;"></textarea>
                    </td>
                </tr>
                <tr>
                    <td style="padding:6px 0; font-weight:bold;"><?php echo _T("Comment", "mobile"); ?></td>
                    <td style="padding:6px 0;">
                        <input type="text" id="appsetting_comment" name="appsetting_comment"
                               placeholder="<?php echo _T("Optional comment", "mobile"); ?>"
                               style="width:100%; padding:5px; box-sizing:border-box;" />
                    </td>
                </tr>
            </table>
            <div id="appsetting_modal_error" style="display:none; color:#c0392b; font-size:0.9em; margin-bottom:10px; padding:6px 10px; background:#fff0f0; border:1px solid #f5c6cb; border-radius:3px;"></div>
            <div style="margin-top:20px; text-align:right;">
                <button type="button" id="cancel_appsetting_btn" class="btnSecondary" style="margin-right:8px;"><?php echo _T("Cancel", "mobile"); ?></button>
                <button type="button" id="add_appsetting_btn" class="btnPrimary"><?php echo _T("Add Setting", "mobile"); ?></button>
            </div>
        </div>
    </div>
</div>

<?php
$filtersHtml = ob_get_clean();
$form->push(new Table());
$form->add(new TrFormElementcollapse(new textTpl($filtersHtml)));
$form->pop();

$configAppSettings = isset($config['applicationSettings']) && is_array($config['applicationSettings']) ? $config['applicationSettings'] : array();

ob_start();
?>
<style>
#tab-table-appsettings-results td.action ul.action { line-height: normal; }
</style>
<table id="tab-table-appsettings-results" class="listinfos">
    <thead>
        <tr>
            <th><?php echo _T("Package ID", "mobile"); ?></th>
            <th><?php echo _T("Application Name", "mobile"); ?></th>
            <th><?php echo _T("Attribute", "mobile"); ?></th>
            <th><?php echo _T("Value", "mobile"); ?></th>
            <th><?php echo _T("Comment", "mobile"); ?></th>
            <th><?php echo _T("Creation Date", "mobile"); ?></th>
            <th class="col-action">Actions</th>
        </tr>
    </thead>
    <tbody id="appsettings_table_body">
        <?php foreach ($configAppSettings as $idx => $setting):
                $appName = isset($setting['applicationName']) ? $setting['applicationName'] : '';
                $appPkg = isset($setting['applicationPkg']) ? $setting['applicationPkg'] : '';
                $settingName = isset($setting['name']) ? $setting['name'] : '';
                $settingValue = isset($setting['value']) ? $setting['value'] : '';
                $settingComment = isset($setting['comment']) ? $setting['comment'] : '';
                $lastUpdate = isset($setting['lastUpdate']) ? $setting['lastUpdate'] : 0;
                $createDate = $lastUpdate ? date('d/m/Y H:i', $lastUpdate) : '';
                $appId = isset($setting['applicationId']) ? $setting['applicationId'] : '';
        ?>
        <tr class="appsetting-row" style="border: 1px solid #ddd;" data-idx="<?php echo $idx; ?>"
            data-app-id="<?php echo htmlspecialchars($appId); ?>"
            data-app-name="<?php echo htmlspecialchars($appName); ?>"
            data-app-pkg="<?php echo htmlspecialchars($appPkg); ?>"
            data-setting-name="<?php echo htmlspecialchars($settingName); ?>"
            data-setting-value="<?php echo htmlspecialchars($settingValue); ?>"
            data-setting-comment="<?php echo htmlspecialchars($settingComment); ?>">
            <td><small style="color:#666;"><?php echo htmlspecialchars($appPkg); ?></small></td>
            <td><strong><?php echo htmlspecialchars($appName); ?></strong></td>
            <td><?php echo htmlspecialchars($settingName); ?></td>
            <td><?php echo htmlspecialchars($settingValue); ?></td>
            <td><?php echo htmlspecialchars($settingComment); ?></td>
            <td style="white-space:nowrap;"><?php echo htmlspecialchars($createDate); ?></td>
            <td class="action">
                <ul class="action">
                    <li class="edit"><a href="#" class="appsetting-edit-btn" data-idx="<?php echo $idx; ?>" title="<?php echo _T('Edit', 'mobile'); ?>">&nbsp;</a></li>
                    <li class="delete"><a href="#" class="appsetting-delete-btn" data-idx="<?php echo $idx; ?>" title="<?php echo _T('Delete', 'mobile'); ?>">&nbsp;</a></li>
                </ul>
                <input type="hidden" class="appsetting-data" name="appsetting_data_<?php echo $idx; ?>" value="<?php echo htmlspecialchars(json_encode($setting)); ?>" />
                <input type="hidden" class="appsetting-remove-field" name="appsetting_remove_<?php echo $idx; ?>" value="0" />
            </td>
        </tr>
        <?php endforeach; ?>
    </tbody>
</table>
<?php
$resultsHtml = ob_get_clean();
$form->push(new Table());
$form->add(new TrFormElementcollapse(new textTpl($resultsHtml)));
$form->pop();

$form->pop(); // end Appsettings div

$form->push(new Div(array('id' => 'tab-files', 'data-panel' => 'files', 'style' => 'display:none;')));

ob_start();
?>
<div id="tab-table-files-filters" class="searchbox" style="margin-bottom: 12px;">
    <div id="searchBest">
        <span class="searchfield">
            <select id="file_column_filter" name="file_column_filter" class="searchfieldreal noborder">
                <option value="all"><?php echo _T("All columns", "mobile"); ?></option>
                <option value="name"><?php echo _T("URL / Name", "mobile"); ?></option>
                <option value="desc"><?php echo _T("Description", "mobile"); ?></option>
                <option value="path"><?php echo _T("Path on device", "mobile"); ?></option>
            </select>
        </span>
        <span class="searchfield">
            <input type="text" id="file_search_filter" name="file_search_filter" class="searchfieldreal" placeholder="<?php echo _T("Search for a file", "mobile"); ?>" />
            <button type="button" class="search-clear" aria-label="<?php echo _T('Clear search', 'base'); ?>"
                            onclick="jQuery('#file_search_filter').val(''); jQuery('#file_search_filter').trigger('input');"></button>
        </span>
        <button onclick="jQuery('#file_search_filter').trigger('input'); return false;"><?php echo _T("Search", "glpi");?></button>
        <span class="loader" aria-hidden="true"></span>
    </div>
</div>
<?php
$filtersHtml = ob_get_clean();
$form->push(new Table());
$form->add(new TrFormElementcollapse(new textTpl($filtersHtml)));
$form->pop();

$configFiles = isset($config['files']) && is_array($config['files']) ? $config['files'] : array();
$allFiles = xmlrpc_get_hmdm_files();
if (!is_array($allFiles)) { $allFiles = array(); }

ob_start();
?>
<table id="tab-table-files-results" class="listinfos" style="width:100%;margin-bottom:12px;">
    <thead>
        <tr>
            <th><?php echo _T("URL", "mobile"); ?></th>
            <th><?php echo _T("File description", "mobile"); ?></th>
            <th><?php echo _T("Path on device", "mobile"); ?></th>
            <th><?php echo _T("Action", "mobile"); ?></th>
            <th><?php echo _T("Variable", "mobile"); ?></th>
        </tr>
    </thead>
    <tbody id="file_table_body">
        <?php foreach ($allFiles as $idx => $file):
                $fileId = isset($file['id']) ? $file['id'] : '';
                $filePath = isset($file['filePath']) ? $file['filePath'] : '';
                $fileName = basename($filePath);
                $fileUrl = isset($file['url']) ? $file['url'] : '';
                $fileDescription = isset($file['description']) ? $file['description'] : '';
                $fileDevicePath = isset($file['devicePath']) ? $file['devicePath'] : '';
                $fileReplaceVariables = isset($file['replaceVariables']) ? $file['replaceVariables'] : false;
                
                $fileAction = 0; // Exclude by default
                foreach ($configFiles as $cf) {
                    $configFileId = isset($cf['fileId']) ? $cf['fileId'] : (isset($cf['id']) ? $cf['id'] : null);
                    if ($configFileId && $configFileId == $fileId) {
                        if (isset($cf['remove']) && $cf['remove']) {
                            $fileAction = 2; // Remove
                        } else {
                            $fileAction = 1; // Include
                        }
                        break;
                    }
                }
        ?>
        <tr class="file-row" style="border: 1px solid #ddd;" data-file-id="<?php echo htmlspecialchars($fileId); ?>" data-file-name="<?php echo htmlspecialchars($fileName); ?>" data-file-desc="<?php echo htmlspecialchars($fileDescription); ?>" data-file-path="<?php echo htmlspecialchars($fileDevicePath); ?>">
            <td><strong class="file-name-text"><?php echo htmlspecialchars($fileUrl ? $fileUrl : $fileName); ?></strong></td>
            <td><?php echo htmlspecialchars($fileDescription); ?></td>
            <td><?php echo htmlspecialchars($fileDevicePath); ?></td>
            <td>
                <select name="file_action_<?php echo $idx; ?>" class="file-action-select form-control" style="width:100%;">
                    <option value="1"<?php echo ($fileAction === 1 ? ' selected' : ''); ?>><?php echo _T("Include", "mobile"); ?></option>
                    <option value="0"<?php echo ($fileAction === 0 ? ' selected' : ''); ?>><?php echo _T("Exclude", "mobile"); ?></option>
                    <option value="2"<?php echo ($fileAction === 2 ? ' selected' : ''); ?>><?php echo _T("Remove", "mobile"); ?></option>
                </select>
            </td>
            <td style="text-align:center;">
                <?php echo $fileReplaceVariables ? _T("Yes", "mobile") : _T("No", "mobile"); ?>
            </td>
        </tr>
        <?php endforeach; ?>
    </tbody>
</table>
<div id="files-pagination" style="margin-bottom: 12px;"></div>
<?php
$resultsHtml = ob_get_clean();
$form->push(new Table());
$form->add(new TrFormElementcollapse(new textTpl($resultsHtml)));
$form->pop();

$form->pop(); // end Files table
$form->pop(); // end Files div

$form->display();
?>

<style>
  .pw-wrap { position: relative; display: inline-block; vertical-align: middle; }
  .pw-wrap > .pw-toggle {
    position: absolute; right: 1rem; top: 50%; transform: translateY(-50%);
    border: 0; background: transparent; cursor: pointer; padding: 0;
    width: 1.2rem; height: 1.2rem; line-height: 1; z-index: 2;
  }
  .pw-toggle img { width: 100%; height: 100%; display: block; pointer-events: none; }
</style>

<script type="text/javascript">
jQuery(document).ready(function() {
    function wirePwToggle(id) {
        var $input = jQuery('#' + id);
        if (!$input.length) { return; }

        var $wrap = jQuery('#container_input_' + id);
        if (!$wrap.length) { $wrap = $input.closest('span,div,td'); }
        $wrap.addClass('pw-wrap');

        var $btn = $wrap.find('.pw-toggle[data-for="' + id + '"]');
        if (!$btn.length) {
            $btn = jQuery('<button type="button" class="pw-toggle" data-for="' + id + '" aria-label="Show password" aria-controls="' + id + '" aria-pressed="false" data-open="img/login/open.svg" data-close="img/login/close.svg"><img class="pw-icon" alt=""></button>');
            $wrap.append($btn);
        } else if (!$btn.find('img.pw-icon').length) {
            $btn.append('<img class="pw-icon" alt="">');
        }

        function syncBtn(isHidden) {
            var $icon = $btn.find('img.pw-icon');
            var open = $btn.data('open') || '';
            var close = $btn.data('close') || '';
            $icon.attr('src', isHidden ? close : open);
            $btn.attr('aria-label', isHidden ? 'Show password' : 'Hide password')
                .attr('aria-pressed', !isHidden);
        }
        syncBtn(($input.attr('type') === 'password'));

        $btn.off('click').on('click', function() {
            var wasHidden = ($input.attr('type') === 'password');
            var newType = wasHidden ? 'text' : 'password';
            var start = $input[0] && $input[0].selectionStart;
            var end = $input[0] && $input[0].selectionEnd;
            $input.attr('type', newType);
            try { if (start != null && end != null) { $input[0].setSelectionRange(start, end); } } catch (e) {}
            syncBtn(newType === 'password');
            $input.trigger('focus');
        });
    }

    wirePwToggle('config_password');

    function toggleTimeoutRow() {
        var checked = jQuery('input[name="config_manage_timeout"]').is(':checked');
        if (checked) {
            jQuery('.timeout-row').show();
            var $t = jQuery('#config_timeout');
            var def = $t.data('default-timeout');
            if ($t.val() === '' && typeof def !== 'undefined') { $t.val(def); }
        } else {
            jQuery('.timeout-row').hide();
        }
    }
    jQuery('input[name="config_manage_timeout"]').on('change', toggleTimeoutRow);

    function toggleTimeZoneRow() {
        var val = jQuery('select[name="config_timezone_mode"]').val();
        if (val === 'manual') {
            jQuery('.timezone-row').show();
        } else {
            jQuery('.timezone-row').hide();
        }
    }
    jQuery('select[name="config_timezone_mode"]').on('change', toggleTimeZoneRow);

    function toggleAppUpdateWindow() {
        var on = jQuery('input[name="config_schedule_app_update"]').is(':checked');
        if (on) {
            jQuery('.app-update-row').show();
        } else {
            jQuery('.app-update-row').hide();
        }
    }
    jQuery('input[name="config_schedule_app_update"]').on('change', toggleAppUpdateWindow);

    function toggleSystemUpdateWindow() {
        var val = jQuery('input[name="config_system_update"]:checked').val();
        if (val === '2') {
            jQuery('.system-update-row').show();
        } else {
            jQuery('.system-update-row').hide();
        }
    }
    jQuery('input[name="config_system_update"]').on('change', toggleSystemUpdateWindow);

    function toggleVolumeSlider() {
        var on = jQuery('input[name="config_manage_volume"]').is(':checked');
        if (on) {
            jQuery('.volume-row').show();
        } else {
            jQuery('.volume-row').hide();
        }
    }
    jQuery('input[name="config_manage_volume"]').on('change', toggleVolumeSlider);

    function toggleKeepAliveTime() {
        var pushOption = jQuery('select[name="config_push_options"]').val();
        if (pushOption === 'mqttAlarm') {
            jQuery('.keepalive-row').show();
        } else {
            jQuery('.keepalive-row').hide();
        }
    }
    jQuery('select[name="config_push_options"]').on('change', toggleKeepAliveTime);

    function toggleBrightnessSlider() {
        var val = jQuery('input[name="config_brightness"]:checked').val();
        var show = (val === '0');
        if (show) {
            jQuery('#config_brightness_value').show();
            jQuery('#brightness_value_display').show();
        } else {
            jQuery('#config_brightness_value').hide();
            jQuery('#brightness_value_display').hide();
        }
    }
    jQuery('input[name="config_brightness"]').on('change', toggleBrightnessSlider);
    
    function toggleDesignFields() {
        var useDefault = jQuery('input[name="config_use_default_design"]').is(':checked');
        if (useDefault) {
            jQuery('.design-field').find('input, select, textarea').prop('readonly', true).prop('disabled', true);
        } else {
            jQuery('.design-field').find('input, select, textarea').prop('readonly', false).prop('disabled', false);
        }
    }
    jQuery('input[name="config_use_default_design"]').on('change', toggleDesignFields);
    
    function toggleDesktopTitleRow() {
        var headerVal = jQuery('select[name="config_desktop_title_mode"]').val();
        if (headerVal === 'TEMPLATE') {
            jQuery('.desktop-title-row').show();
        } else {
            jQuery('.desktop-title-row').hide();
        }
    }
    jQuery('select[name="config_desktop_title_mode"]').on('change', toggleDesktopTitleRow);
    
    function toggleKioskCheckboxes() {
        var kioskMode = jQuery('input[name="config_kiosk_mode"]').is(':checked');
        if (kioskMode) {
            jQuery('.kiosk-checkbox').show();
            jQuery('.permissive-row').hide();
            jQuery('.lock-safe-settings-row').hide();
            jQuery('.allowed-classes-row').hide();
        } else {
            jQuery('.kiosk-checkbox').hide();
            jQuery('.permissive-row').show();
            jQuery('.lock-safe-settings-row').show();
            jQuery('.allowed-classes-row').show();
        }
    }
    jQuery('input[name="config_kiosk_mode"]').on('change', toggleKioskCheckboxes);
    
    function togglePermissiveDependents() {
        var permissive = jQuery('input[name="config_permissive"]').is(':checked');
        var kioskMode = jQuery('input[name="config_kiosk_mode"]').is(':checked');
        
        if (permissive) {
            jQuery('.lock-safe-settings-row').hide();
            jQuery('.allowed-classes-row').hide();
            jQuery('.restrictions-row').hide();
            jQuery('input[name="config_lock_safe_settings"]').prop('disabled', true);
            jQuery('textarea[name="config_allowed_classes"]').prop('disabled', true);
            jQuery('textarea[name="config_restrictions"]').prop('disabled', true);
        } else {
            if (!kioskMode) {
                jQuery('.lock-safe-settings-row').show();
            }
            jQuery('.allowed-classes-row').show();
            jQuery('.restrictions-row').show();
            jQuery('input[name="config_lock_safe_settings"]').prop('disabled', false);
            jQuery('textarea[name="config_allowed_classes"]').prop('disabled', false);
            jQuery('textarea[name="config_restrictions"]').prop('disabled', false);
        }
    }
    jQuery('input[name="config_permissive"]').on('change', togglePermissiveDependents);

    // tabs
    var tabNames = ['common', 'design', 'apps', 'mdm', 'appsettings', 'files'];
    tabNames.forEach(function(name, idx) {
        var $container = jQuery('#tab-' + name);
        if (idx === 0) {
            $container.show().addClass('active-tab');
        } else {
            $container.hide().removeClass('active-tab');
        }
        var $innerTable = $container.find('table').first();
        if ($innerTable.length) {
            $innerTable.attr('id', 'tab-table-' + name);
        }
    });

    document.querySelectorAll('.tabselector li').forEach(function(tab) {
        tab.querySelector('a').addEventListener('click', function(e) {
            e.preventDefault();
            var target = this.getAttribute('data-tab');

            document.querySelectorAll('.tabselector li').forEach(function(item) {
                item.classList.remove('tabactive');
            });
            tab.classList.add('tabactive');

            document.querySelectorAll('[data-panel]').forEach(function(panel) {
                var isTarget = panel.getAttribute('data-panel') === target;
                panel.hidden = !isTarget;
                panel.style.display = isTarget ? '' : 'none';
            });

            if (target === 'apps') {
                if (!$appAllRows || $appAllRows.length === 0) {
                    captureOriginalRows();
                }
                refreshApps();
            }
        });
    });

    var ANDROID_PERMISSIONS = [
        { name: 'android.permission.CAMERA',                     label: '<?php echo addslashes(_T("Camera", "mobile")); ?>' },
        { name: 'android.permission.RECORD_AUDIO',               label: '<?php echo addslashes(_T("Microphone", "mobile")); ?>' },
        { name: 'android.permission.ACCESS_FINE_LOCATION',       label: '<?php echo addslashes(_T("Location (precise)", "mobile")); ?>' },
        { name: 'android.permission.ACCESS_COARSE_LOCATION',     label: '<?php echo addslashes(_T("Location (approximate)", "mobile")); ?>' },
        { name: 'android.permission.ACCESS_BACKGROUND_LOCATION', label: '<?php echo addslashes(_T("Location (background)", "mobile")); ?>' },
        { name: 'android.permission.READ_CONTACTS',              label: '<?php echo addslashes(_T("Contacts (read)", "mobile")); ?>' },
        { name: 'android.permission.WRITE_CONTACTS',             label: '<?php echo addslashes(_T("Contacts (write)", "mobile")); ?>' },
        { name: 'android.permission.READ_EXTERNAL_STORAGE',      label: '<?php echo addslashes(_T("Storage (read)", "mobile")); ?>' },
        { name: 'android.permission.WRITE_EXTERNAL_STORAGE',     label: '<?php echo addslashes(_T("Storage (write)", "mobile")); ?>' },
        { name: 'android.permission.READ_MEDIA_IMAGES',          label: '<?php echo addslashes(_T("Photos", "mobile")); ?>' },
        { name: 'android.permission.READ_MEDIA_VIDEO',           label: '<?php echo addslashes(_T("Videos", "mobile")); ?>' },
        { name: 'android.permission.READ_MEDIA_AUDIO',           label: '<?php echo addslashes(_T("Audio files", "mobile")); ?>' },
        { name: 'android.permission.READ_PHONE_STATE',           label: '<?php echo addslashes(_T("Phone state", "mobile")); ?>' },
        { name: 'android.permission.CALL_PHONE',                 label: '<?php echo addslashes(_T("Make calls", "mobile")); ?>' },
        { name: 'android.permission.READ_CALL_LOG',              label: '<?php echo addslashes(_T("Call log (read)", "mobile")); ?>' },
        { name: 'android.permission.SEND_SMS',                   label: '<?php echo addslashes(_T("Send SMS", "mobile")); ?>' },
        { name: 'android.permission.RECEIVE_SMS',                label: '<?php echo addslashes(_T("Receive SMS", "mobile")); ?>' },
        { name: 'android.permission.READ_SMS',                   label: '<?php echo addslashes(_T("Read SMS", "mobile")); ?>' },
        { name: 'android.permission.READ_CALENDAR',              label: '<?php echo addslashes(_T("Calendar (read)", "mobile")); ?>' },
        { name: 'android.permission.WRITE_CALENDAR',             label: '<?php echo addslashes(_T("Calendar (write)", "mobile")); ?>' },
        { name: 'android.permission.BODY_SENSORS',               label: '<?php echo addslashes(_T("Body sensors", "mobile")); ?>' },
        { name: 'android.permission.ACTIVITY_RECOGNITION',       label: '<?php echo addslashes(_T("Activity recognition", "mobile")); ?>' },
        { name: 'android.permission.BLUETOOTH_SCAN',             label: '<?php echo addslashes(_T("Bluetooth (scan)", "mobile")); ?>' },
        { name: 'android.permission.BLUETOOTH_CONNECT',          label: '<?php echo addslashes(_T("Bluetooth (connect)", "mobile")); ?>' },
        { name: 'android.permission.POST_NOTIFICATIONS',         label: '<?php echo addslashes(_T("Notifications", "mobile")); ?>' }
    ];

    function openPermissionsPopup(idx, appName) {
        var current = {};
        try { current = JSON.parse(jQuery('#app-permissions-' + idx).val() || '{}'); } catch(e) {}

        function buildOpts(val) {
            var map = {
                '':      '<?php echo addslashes(_T("Default (ask user)", "mobile")); ?>',
                'grant': '<?php echo addslashes(_T("Grant", "mobile")); ?>',
                'deny':  '<?php echo addslashes(_T("Deny", "mobile")); ?>'
            };
            return Object.keys(map).map(function(v) {
                return '<option value="' + v + '"' + (v === val ? ' selected' : '') + '>' + map[v] + '</option>';
            }).join('');
        }

        var rows = '';
        ANDROID_PERMISSIONS.forEach(function(p) {
            rows += '<tr style="border-bottom:1px solid #f0f0f0;">'
                  + '<td style="padding:10px 0;width:60%;">' + p.label + '</td>'
                  + '<td style="padding:10px 0;"><select class="perm-row-select form-control" data-perm="' + p.name + '">' + buildOpts(current[p.name] || '') + '</select></td>'
                  + '</tr>';
        });

        var modal = '<div id="_perms_modal" style="position:fixed;top:0;left:0;width:100%;height:100%;background:rgba(0,0,0,0.5);z-index:9999;overflow-y:auto;">'
            + '<div style="background:#fff;width:600px;margin:60px auto 40px;border-radius:6px;overflow:hidden;box-shadow:0 8px 32px rgba(0,0,0,0.25);">'
            + '<div style="background:#25607d;padding:16px 24px;display:flex;align-items:center;justify-content:space-between;">'
            + '<span style="color:#fff;font-size:1.15em;font-weight:600;">' + appName + '</span>'
            + '<button type="button" id="_perms_close" style="background:none;border:none;color:#fff;font-size:1.5em;line-height:1;cursor:pointer;padding:0 4px;opacity:0.85;">&times;</button>'
            + '</div>'
            + '<div style="padding:24px;max-height:55vh;overflow-y:auto;">'
            + '<table style="width:100%;border-collapse:collapse;"><tbody>' + rows + '</tbody></table>'
            + '</div>'
            + '<div style="padding:16px 24px;border-top:1px solid #eee;text-align:right;">'
            + '<button type="button" class="btnPrimary" id="_perms_save"><?php echo addslashes(_T("Save", "mobile")); ?></button>'
            + ' <button type="button" class="btnSecondary" id="_perms_cancel"><?php echo addslashes(_T("Cancel", "mobile")); ?></button>'
            + '</div></div></div>';

        jQuery('body').append(modal);

        jQuery('#_perms_close, #_perms_cancel').on('click', function() {
            jQuery('#_perms_modal').remove();
        });
        jQuery('#_perms_modal').on('click', function(e) {
            if (e.target.id === '_perms_modal') { jQuery('#_perms_modal').remove(); }
        });

        jQuery('#_perms_save').on('click', function() {
            var result = {};
            jQuery('#_perms_modal .perm-row-select').each(function() {
                var val = jQuery(this).val();
                if (val !== '') { result[jQuery(this).data('perm')] = val; }
            });
            var json = Object.keys(result).length ? JSON.stringify(result) : '';
            jQuery('#app-permissions-' + idx).val(json);
            if ($appAllRows) {
                jQuery.each($appAllRows, function(i, $row) {
                    if ($row.find('#app-permissions-' + idx).length) {
                        $row.find('#app-permissions-' + idx).val(json);
                    }
                });
            }
            jQuery('#_perms_modal').remove();
        });
    }

    jQuery(document).on('click', '.open-permissions-popup', function() {
        openPermissionsPopup(jQuery(this).data('idx'), jQuery(this).data('app-name'));
    });

    function updatePerAppPermissionsColumn() {
        var permSelect = document.querySelector('select[name="config_app_permissions"]');
        var show = permSelect && permSelect.value === 'PERAPP';
        document.querySelectorAll('.col-app-permissions').forEach(function(el) {
            el.style.display = show ? '' : 'none';
        });
    }
    updatePerAppPermissionsColumn();
    var _permSelect = document.querySelector('select[name="config_app_permissions"]');
    if (_permSelect) {
        _permSelect.addEventListener('change', updatePerAppPermissionsColumn);
    }

    function openVersionModal(idx, appName, appRealId, savedVersionId, savedVersionStr, appliedVersionId, skipVersion) {
        var versionsUrl = '<?php echo urlStrRedirect("mobile/mobile/ajaxAppVersions"); ?>&app_id=' + appRealId;

        jQuery.getJSON(versionsUrl, function(versions) {
            if (!versions || !versions.length) { return; }

            var options = versions.map(function(v) {
                return '<option value="' + v.id + '"' + (v.id == appliedVersionId ? ' selected' : '') + '>' + v.version + '</option>';
            }).join('');

            var modal = '<div id="_ver_modal" style="position:fixed;top:0;left:0;width:100%;height:100%;background:rgba(0,0,0,0.5);z-index:9999;overflow-y:auto;">'
                + '<div style="background:#fff;width:480px;margin:80px auto 40px;border-radius:6px;overflow:hidden;box-shadow:0 8px 32px rgba(0,0,0,0.25);">'
                + '<div style="background:#25607d;padding:16px 24px;display:flex;align-items:center;justify-content:space-between;">'
                + '<span style="color:#fff;font-size:1.15em;font-weight:600;">' + appName + '</span>'
                + '<button type="button" id="_ver_close" style="background:none;border:none;color:#fff;font-size:1.5em;line-height:1;cursor:pointer;padding:0 4px;opacity:0.85;">&times;</button>'
                + '</div>'
                + '<div style="padding:24px;">'
                + '<table style="width:100%;border-collapse:collapse;">'
                + '<tr style="border-bottom:1px solid #f0f0f0;"><td style="padding:10px 0;width:50%;"><?php echo addslashes(_T("Saved version", "mobile")); ?></td>'
                + '<td style="padding:10px 0;"><strong>' + savedVersionStr + '</strong></td></tr>'
                + '<tr style="border-bottom:1px solid #f0f0f0;"><td style="padding:10px 0;"><?php echo addslashes(_T("Version", "mobile")); ?></td>'
                + '<td style="padding:10px 0;"><select id="_ver_select" class="form-control">' + options + '</select></td></tr>'
                + '<tr><td style="padding:10px 0;"><?php echo addslashes(_T("Skip version check", "mobile")); ?></td>'
                + '<td style="padding:10px 0;"><input type="checkbox" id="_ver_skip"' + (skipVersion ? ' checked' : '') + '></td></tr>'
                + '</table>'
                + '</div>'
                + '<div style="padding:16px 24px;border-top:1px solid #eee;text-align:right;">'
                + '<button type="button" class="btnPrimary" id="_ver_save"><?php echo addslashes(_T("Apply", "mobile")); ?></button>'
                + ' <button type="button" class="btnSecondary" id="_ver_cancel"><?php echo addslashes(_T("Cancel", "mobile")); ?></button>'
                + '</div></div></div>';

            jQuery('body').append(modal);

            function checkIsDowngrade(selectedId) {
                var result = false;
                versions.forEach(function(v) {
                    if (v.id == selectedId && v.id != savedVersionId) {
                        versions.forEach(function(cv) {
                            if (cv.id == savedVersionId && cv.versionCode > v.versionCode) {
                                result = true;
                            }
                        });
                    }
                });
                return result;
            }

            jQuery('#_ver_select').on('change', function() {
                if (checkIsDowngrade(parseInt(jQuery(this).val()))) {
                    jQuery('#_ver_skip').prop('checked', true).prop('disabled', true);
                } else {
                    jQuery('#_ver_skip').prop('checked', false).prop('disabled', false);
                }
            });

            jQuery('#_ver_close, #_ver_cancel').on('click', function() { jQuery('#_ver_modal').remove(); });
            jQuery('#_ver_modal').on('click', function(e) { if (e.target.id === '_ver_modal') { jQuery('#_ver_modal').remove(); } });

            jQuery('#_ver_save').on('click', function() {
                var newId = parseInt(jQuery('#_ver_select').val());
                var newVer = jQuery('#_ver_select option:selected').text();

                var isDowngrade = checkIsDowngrade(newId);
                var skip = isDowngrade ? 1 : (jQuery('#_ver_skip').is(':checked') ? 1 : 0);

                function applyVersion() {
                    jQuery('#_ver_modal').remove();
                    var $row = jQuery('[data-idx="' + idx + '"]');
                    $row.find('.app-usedversionid').val(newId);
                    $row.find('.app-skipversion').val(skip);
                    $row.find('.app-version-link').text(newVer);
                    $row.find('.app-upgrade-link').closest('small').remove();
                    if ($appAllRows) {
                        jQuery.each($appAllRows, function(i, $r) {
                            if ($r.attr('data-idx') == idx) {
                                $r.find('.app-usedversionid').val(newId);
                                $r.find('.app-skipversion').val(skip);
                                $r.find('.app-version-link').text(newVer);
                                $r.find('.app-upgrade-link').closest('small').remove();
                            }
                        });
                    }
                }

                if (isDowngrade) {
                    jQuery('#_ver_modal').remove();
                    var warn = '<div id="_ver_confirm" style="position:fixed;top:0;left:0;width:100%;height:100%;background:rgba(0,0,0,0.5);z-index:10000;overflow-y:auto;">'
                        + '<div style="background:#fff;width:440px;margin:120px auto 40px;border-radius:6px;overflow:hidden;box-shadow:0 8px 32px rgba(0,0,0,0.25);">'
                        + '<div style="background:#c0392b;padding:16px 24px;display:flex;align-items:center;justify-content:space-between;">'
                        + '<span style="color:#fff;font-size:1.15em;font-weight:600;"><?php echo addslashes(_T("Confirm downgrade", "mobile")); ?></span>'
                        + '</div>'
                        + '<div style="padding:24px;font-size:1em;line-height:1.6;">'
                        + '<p><?php echo addslashes(_T("Downgrading will uninstall the current version first, wiping all app data. This cannot be undone.", "mobile")); ?></p>'
                        + '<p><strong>' + appName + '</strong> to ' + newVer + '</p>'
                        + '</div>'
                        + '<div style="padding:16px 24px;border-top:1px solid #eee;text-align:right;">'
                        + '<button type="button" class="btnDanger" id="_ver_confirm_ok"><?php echo addslashes(_T("Downgrade", "mobile")); ?></button>'
                        + ' <button type="button" class="btnSecondary" id="_ver_confirm_cancel"><?php echo addslashes(_T("Cancel", "mobile")); ?></button>'
                        + '</div></div></div>';
                    jQuery('body').append(warn);
                    jQuery('#_ver_confirm_ok').on('click', function() { jQuery('#_ver_confirm').remove(); applyVersion(); });
                    jQuery('#_ver_confirm_cancel').on('click', function() { jQuery('#_ver_confirm').remove(); });
                } else {
                    applyVersion();
                }
            });
        });
    }

    jQuery(document).on('click', '.app-version-link', function(e) {
        e.preventDefault();
        var $row = jQuery(this).closest('tr');
        var idx = $row.data('idx');
        var appName = $row.data('appName');
        var appRealId = $row.data('appRealId');
        var savedVersionId = parseInt($row.data('savedVersionId'));
        var savedVersionStr = $row.data('savedVersionStr');
        var appliedVersionId = parseInt($row.find('.app-usedversionid').val());
        var skipVersion = parseInt($row.find('.app-skipversion').val()) === 1;
        openVersionModal(idx, appName, appRealId, savedVersionId, savedVersionStr, appliedVersionId, skipVersion);
    });

    jQuery(document).on('click', '.app-upgrade-link', function(e) {
        e.preventDefault();
        var $row = jQuery(this).closest('tr');
        var idx = $row.data('idx');
        var latestId = parseInt(jQuery(this).data('latestId'));
        var latestVer = jQuery(this).data('latestVer');
        $row.find('.app-usedversionid').val(latestId);
        $row.find('.app-version-link').text(latestVer);
        jQuery(this).closest('small').remove();
        if ($appAllRows) {
            jQuery.each($appAllRows, function(i, $r) {
                if ($r.attr('data-idx') == idx) {
                    $r.find('.app-usedversionid').val(latestId);
                    $r.find('.app-version-link').text(latestVer);
                    $r.find('.app-upgrade-link').closest('small').remove();
                }
            });
        }
    });

    jQuery(document).on('change', '.app-action-select', function() {
        var $row = jQuery(this).closest('tr');
        var actionValue = parseInt(jQuery(this).val());
        var $iconSelect = $row.find('.app-icon-select');
        var $orderInput = $row.find('.app-order-input');
        
        if (actionValue === 1) {
            $iconSelect.show();
            $orderInput.show();
        } else {
            $iconSelect.hide();
            $orderInput.hide();
        }
    });

    jQuery(document).on('change', '.app-icon-select', function() {
        var $row = jQuery(this).closest('tr');
        var iconValue = parseInt(jQuery(this).val());
        var $orderInput = $row.find('.app-order-input');
        
        if (iconValue === 1) {
            $orderInput.show();
        } else {
            $orderInput.hide();
        }
    });

    var appPageSize = 10;
    var appCurrentPage = 1;
    var $appTableBody = jQuery('#tab-apps #app_table_body');
    var $appAllRows = null;
    
    function captureOriginalRows() {
        $appAllRows = [];
        jQuery('#tab-table-apps-results tbody tr').each(function() {
            $appAllRows.push(jQuery(this).clone());
        });
    }

    function parseBool(val) {
        return val === true || val === '1' || val === 1;
    }

    function updateAppsPagination(totalPages, total) {
        var $p = jQuery('#apps-pagination');
        if (!$p.length) { return; }
        var prevDisabled = (appCurrentPage <= 1) ? 'disabled' : '';
        var nextDisabled = (appCurrentPage >= totalPages) ? 'disabled' : '';
        var html = '';
        html += '<div style="display:flex; align-items:center; gap:10px;">';
        html += '<button type="button" class="btn btn-default" id="apps-prev" ' + prevDisabled + '>&laquo;</button>';
        html += '<span>Page ' + appCurrentPage + ' / ' + totalPages + ' (' + total + ' apps)</span>';
        html += '<button type="button" class="btn btn-default" id="apps-next" ' + nextDisabled + '>&raquo;</button>';
        html += '</div>';
        $p.html(html);
        jQuery('#apps-prev').off('click').on('click', function() {
            if (appCurrentPage > 1) { appCurrentPage -= 1; renderAppsPage(); }
        });
        jQuery('#apps-next').off('click').on('click', function() {
            if (appCurrentPage < totalPages) { appCurrentPage += 1; renderAppsPage(); }
        });
    }

    function renderAppsPage() {
        if (!$appTableBody.length || !$appAllRows) { return; }
        var search = (jQuery('#app_search_filter').val() || '').toLowerCase();
        var systemMode = (jQuery('#app_system_filter').val() || 'user');
        var showSystem = (systemMode === 'all');
        var sortBy = (jQuery('#app_sort_by').val() || 'pkg');
        
        var visibleRows = [];
        
        for (var i = 0; i < $appAllRows.length; i++) {
            var $r = jQuery($appAllRows[i]);
            var nm = ($r.data('appName') || '').toString().toLowerCase();
            var pkg = ($r.data('appPkg') || '').toString().toLowerCase();
            var isSysStr = ($r.attr('data-is-system') || '0');
            var isSys = (isSysStr === '1');
            
            if (!showSystem && isSys) { 
                continue;
            }
            
            if (search) {
                if (nm.indexOf(search) === -1 && pkg.indexOf(search) === -1) {
                    continue;
                }
            }
            
            visibleRows.push($r);
        };
        
        visibleRows.sort(function(a, b) {
            var $a = jQuery(a), $b = jQuery(b);
            var aName = ($a.data('appName') || '').toString().toLowerCase();
            var bName = ($b.data('appName') || '').toString().toLowerCase();
            var aPkg = ($a.data('appPkg') || '').toString().toLowerCase();
            var bPkg = ($b.data('appPkg') || '').toString().toLowerCase();
            if (sortBy === 'name') {
                var cmp = aName.localeCompare(bName);
                if (cmp === 0) { return aPkg.localeCompare(bPkg); }
                return cmp;
            }
            var cmpPkg = aPkg.localeCompare(bPkg);
            if (cmpPkg === 0) { return aName.localeCompare(bName); }
            return cmpPkg;
        });
        
        var total = visibleRows.length;
        var totalPages = Math.max(1, Math.ceil(total / appPageSize));
        if (appCurrentPage > totalPages) { appCurrentPage = totalPages; }
        var start = (appCurrentPage - 1) * appPageSize;
        var end = start + appPageSize;
        
        $appTableBody.empty();
        if (total === 0) {
            var colCount = jQuery('#tab-table-apps-results thead tr th').length || 5;
            var emptyMsg = search
                ? '<?php echo addslashes(_T("No applications match your search", "mobile")); ?>'
                : '<?php echo addslashes(_T("No applications in this configuration", "mobile")); ?>';
            $appTableBody.append('<tr class="empty-state-row"><td colspan="' + colCount + '" style="text-align:center;color:#888;padding:20px;font-style:italic;">' + emptyMsg + '</td></tr>');
        } else {
            for (var i = start; i < end && i < visibleRows.length; i++) {
                var $clone = visibleRows[i].clone();
                $clone.attr('style', 'border: 1px solid #ddd;');
                $clone.appendTo($appTableBody);
            }
        }
        updateAppsPagination(totalPages, total);
    }

    function refreshApps() {
        $appTableBody = jQuery('#tab-apps #app_table_body');
        appCurrentPage = 1;
        renderAppsPage();
    }

    jQuery('#app_search_filter').on('input', function() { refreshApps(); });
    jQuery('#app_sort_by').on('change', function() { refreshApps(); });
    jQuery('#app_system_filter').on('change', function() { refreshApps(); });

    setTimeout(function() {
        toggleTimeoutRow();
        toggleTimeZoneRow();
        toggleAppUpdateWindow();
        toggleSystemUpdateWindow();
        toggleVolumeSlider();
        toggleKeepAliveTime();
        toggleBrightnessSlider();
        toggleDesignFields();
        toggleDesktopTitleRow();
        toggleKioskCheckboxes();
        togglePermissiveDependents();
    }, 100);

    var allApps = <?php echo $appsJson; ?>;
    
    function setupAppAutocomplete(inputId, suggestionsId) {
        var inputEl = document.getElementById(inputId);
        if (!inputEl) return;
        
        var suggestionsEl = document.createElement('ul');
        suggestionsEl.id = suggestionsId;
        suggestionsEl.style.cssText = 'position: absolute; background: white; border: 1px solid #ccc; list-style: none; padding: 0; margin: 0; display: none; z-index: 1000; box-sizing: border-box; max-height: none; overflow-y: visible;';
        
        inputEl.parentElement.style.position = 'relative';
        inputEl.parentElement.appendChild(suggestionsEl);
        
        function positionSuggestions() {
            var rect = inputEl.getBoundingClientRect();
            var parentRect = inputEl.parentElement.getBoundingClientRect();
            var top = (inputEl.offsetTop + inputEl.offsetHeight);
            var left = inputEl.offsetLeft;
            var width = inputEl.offsetWidth;
            suggestionsEl.style.top = top + 'px';
            suggestionsEl.style.left = left + 'px';
            suggestionsEl.style.width = width + 'px';
        }

        var autocompleteTimeout;
        
        inputEl.addEventListener('input', function(e) {
            clearTimeout(autocompleteTimeout);
            var query = e.target.value.toLowerCase();
            
            if (query.length < 1) {
                suggestionsEl.style.display = 'none';
                return;
            }
            
            autocompleteTimeout = setTimeout(function() {
                suggestionsEl.innerHTML = '';
                var matches = allApps.filter(function(app) {
                    return app.name.toLowerCase().indexOf(query) !== -1;
                }).slice(0, 7);
                
                if (matches.length > 0) {
                    positionSuggestions();
                    matches.forEach(function(app) {
                        var li = document.createElement('li');
                        li.style.cssText = 'padding: 8px 12px; cursor: pointer; border-bottom: 1px solid #eee;';
                        li.textContent = app.name;
                        li.title = app.name;
                        li.setAttribute('data-id', app.latestVersion !== undefined ? app.latestVersion : app.id);
                        
                        li.onmouseover = function() {
                            li.style.backgroundColor = '#f0f0f0';
                        };
                        li.onmouseout = function() {
                            li.style.backgroundColor = 'white';
                        };
                        
                        li.onclick = function() {
                            inputEl.value = app.name;
                            var hiddenId = inputId + '_id';
                            var hiddenEl = document.getElementById(hiddenId);
                            if (hiddenEl) {
                                hiddenEl.value = this.getAttribute('data-id');
                            }
                            suggestionsEl.style.display = 'none';
                        };
                        
                        suggestionsEl.appendChild(li);
                    });
                    suggestionsEl.style.display = 'block';
                } else {
                    suggestionsEl.style.display = 'none';
                }
            }, 300);
        });
        
        document.addEventListener('click', function(e) {
            if (e.target.id !== inputId) {
                suggestionsEl.style.display = 'none';
            }
        });

        window.addEventListener('resize', positionSuggestions);
        window.addEventListener('scroll', positionSuggestions, true);
    }
    
    setupAppAutocomplete('config_main_app', 'main-app-suggestions');
    setupAppAutocomplete('config_content_app', 'content-app-suggestions');
    
    jQuery('#open_appsetting_modal_btn').on('click', function() {
        jQuery('#appsetting-modal').fadeIn(200);
    });
    
    jQuery('#close_appsetting_modal_btn, #cancel_appsetting_btn').on('click', function() {
        jQuery('#appsetting-modal').fadeOut(200, function() {
            jQuery('#appsetting_modal_error').hide().text('');
            jQuery('#appsetting_app_name').val('').prop('readonly', false);
            jQuery('#appsetting_app_id').val('');
            jQuery('#appsetting_app_pkg').val('');
            jQuery('#appsetting_name').val('');
            jQuery('#appsetting_value').val('');
            jQuery('#appsetting_comment').val('');
            appSettingSelectedApp = null;
            jQuery('#appsetting_modal_title').text('<?php echo addslashes(_T("Add Application Setting", "mobile")); ?>');
            jQuery('#add_appsetting_btn').text('<?php echo addslashes(_T("Add Setting", "mobile")); ?>');
            jQuery('#appsetting-modal').removeData('editing-row').removeData('editing-idx');
        });
    });

    jQuery('#appsetting-modal').on('click', function(e) {
        if (e.target.id === 'appsetting-modal') {
            jQuery('#appsetting-modal').fadeOut(200, function() {
                jQuery('#appsetting_modal_error').hide().text('');
                jQuery('#appsetting_app_name').val('').prop('readonly', false);
                jQuery('#appsetting_app_id').val('');
                jQuery('#appsetting_app_pkg').val('');
                jQuery('#appsetting_name').val('');
                jQuery('#appsetting_value').val('');
                jQuery('#appsetting_comment').val('');
                appSettingSelectedApp = null;
                jQuery('#appsetting_modal_title').text('<?php echo addslashes(_T("Add Application Setting", "mobile")); ?>');
                jQuery('#add_appsetting_btn').text('<?php echo addslashes(_T("Add Setting", "mobile")); ?>');
                jQuery('#appsetting-modal').removeData('editing-row').removeData('editing-idx');
            });
        }
    });
    
    var appSettingSelectedApp = null;
    
    var inputEl = document.getElementById('appsetting_app_name');
    if (inputEl) {
        var suggestionsEl = document.createElement('ul');
        suggestionsEl.id = 'appsetting-app-suggestions';
        suggestionsEl.style.cssText = 'position: absolute; background: white; border: 1px solid #ccc; list-style: none; padding: 0; margin: 0; display: none; z-index: 1000; box-sizing: border-box; max-height: 200px; overflow-y: auto;';
        
        inputEl.parentElement.appendChild(suggestionsEl);
        
        function positionSuggestions() {
            var rect = inputEl.getBoundingClientRect();
            var top = (inputEl.offsetTop + inputEl.offsetHeight);
            var left = inputEl.offsetLeft;
            var width = inputEl.offsetWidth;
            suggestionsEl.style.top = top + 'px';
            suggestionsEl.style.left = left + 'px';
            suggestionsEl.style.width = width + 'px';
        }

        var autocompleteTimeout;
        
        inputEl.addEventListener('input', function(e) {
            clearTimeout(autocompleteTimeout);
            var query = e.target.value.toLowerCase();
            appSettingSelectedApp = null;
            document.getElementById('appsetting_app_id').value = '';
            document.getElementById('appsetting_app_pkg').value = '';
            
            if (query.length < 1) {
                suggestionsEl.style.display = 'none';
                return;
            }
            
            autocompleteTimeout = setTimeout(function() {
                suggestionsEl.innerHTML = '';
                var matches = allApps.filter(function(app) {
                    return app.name.toLowerCase().indexOf(query) !== -1 || app.pkg.toLowerCase().indexOf(query) !== -1;
                }).slice(0, 10);
                
                if (matches.length > 0) {
                    positionSuggestions();
                    matches.forEach(function(app) {
                        var li = document.createElement('li');
                        li.style.cssText = 'padding: 8px 12px; cursor: pointer; border-bottom: 1px solid #eee;';
                        li.innerHTML = '<strong>' + app.name + '</strong><br><small style="color:#666;">' + app.pkg + '</small>';
                        li.title = app.name + ' (' + app.pkg + ')';
                        li.setAttribute('data-id', app.id);
                        li.setAttribute('data-pkg', app.pkg);
                        li.setAttribute('data-name', app.name);
                        
                        li.onmouseover = function() {
                            li.style.backgroundColor = '#f0f0f0';
                        };
                        li.onmouseout = function() {
                            li.style.backgroundColor = 'white';
                        };
                        
                        li.onclick = function() {
                            appSettingSelectedApp = {
                                id: app.id,
                                name: app.name,
                                pkg: app.pkg
                            };
                            inputEl.value = app.name;
                            document.getElementById('appsetting_app_id').value = app.id;
                            document.getElementById('appsetting_app_pkg').value = app.pkg;
                            suggestionsEl.style.display = 'none';
                        };
                        
                        suggestionsEl.appendChild(li);
                    });
                    suggestionsEl.style.display = 'block';
                } else {
                    suggestionsEl.style.display = 'none';
                }
            }, 200);
        });
        
        document.addEventListener('click', function(e) {
            if (e.target !== inputEl && e.target.parentElement !== suggestionsEl) {
                suggestionsEl.style.display = 'none';
            }
        });
    }
    
    jQuery('#add_appsetting_btn').on('click', function() {
        var appId = jQuery('#appsetting_app_id').val();
        var appName = jQuery('#appsetting_app_name').val().trim();
        var appPkg = jQuery('#appsetting_app_pkg').val();
        var settingName = jQuery('#appsetting_name').val().trim();
        var settingValue = jQuery('#appsetting_value').val();
        var settingComment = jQuery('#appsetting_comment').val().trim();
        
        if (!appId || !appName) {
            jQuery('#appsetting_modal_error').text('<?php echo addslashes(_T("Please select an application", "mobile")); ?>').show();
            return;
        }
        if (!settingName) {
            jQuery('#appsetting_modal_error').text('<?php echo addslashes(_T("Please enter an attribute name", "mobile")); ?>').show();
            return;
        }
        jQuery('#appsetting_modal_error').hide().text('');
        
        var $modal = jQuery('#appsetting-modal');
        var $editingRow = $modal.data('editing-row');
        
        if ($editingRow && $editingRow.length) {
            var idx = $editingRow.data('idx');
            $editingRow.attr('data-app-id', appId);
            $editingRow.attr('data-app-name', appName);
            $editingRow.attr('data-app-pkg', appPkg);
            $editingRow.attr('data-setting-name', settingName);
            $editingRow.attr('data-setting-value', settingValue);
            $editingRow.attr('data-setting-comment', settingComment);
            
            $editingRow.find('td:eq(0)').html('<small style="color: #666;">' + appPkg + '</small>');
            $editingRow.find('td:eq(1)').html('<strong>' + appName + '</strong>');
            $editingRow.find('td:eq(2)').text(settingName);
            $editingRow.find('td:eq(3)').html('<pre style="margin: 0; white-space: pre-wrap; font-size: 11px;">' + settingValue + '</pre>');
            $editingRow.find('td:eq(4)').text(settingComment);
            
            if (!$editingRow.hasClass('appsetting-new')) {
                try {
                    var $dataField = $editingRow.find('.appsetting-data');
                    var settingData = JSON.parse($dataField.val());
                    var originalAppId = settingData.applicationId;
                    var idx = $editingRow.data('idx');
                    
                    if (originalAppId !== parseInt(appId)) {
                        
                        var $removeField = $editingRow.find('input[name="appsetting_remove_' + idx + '"]');
                        if ($removeField.length === 0) {
                            $editingRow.append('<input type="hidden" name="appsetting_remove_' + idx + '" value="1">');
                        } else {
                            $removeField.val('1');
                        }
                        
                        $editingRow.addClass('appsetting-new');
                        $editingRow.removeClass('appsetting-existing');
                        
                        var newIdx = jQuery('#appsettings_table_body tr').length;
                        $editingRow.attr('data-idx', newIdx);
                        $editingRow.find('.appsetting-data').remove();
                        
                        var nowSeconds = Math.floor(Date.now() / 1000);
                        $editingRow.find('td:eq(0)').append(
                            '<input type="hidden" name="appsetting_new_appid_' + newIdx + '" value="' + appId + '">' +
                            '<input type="hidden" name="appsetting_new_appname_' + newIdx + '" value="' + appName + '">' +
                            '<input type="hidden" name="appsetting_new_apppkg_' + newIdx + '" value="' + appPkg + '">'
                        );
                        $editingRow.find('td:eq(2)').append('<input type="hidden" name="appsetting_new_name_' + newIdx + '" value="' + settingName + '">');
                        $editingRow.find('td:eq(3)').append('<input type="hidden" name="appsetting_new_value_' + newIdx + '" value="' + settingValue + '">');
                        $editingRow.find('td:eq(4)').append(
                            '<input type="hidden" name="appsetting_new_comment_' + newIdx + '" value="' + settingComment + '">' +
                            '<input type="hidden" name="appsetting_new_lastupdate_' + newIdx + '" value="' + nowSeconds + '">'
                        );
                        
                        var updateDate = (function(ts){ var d=new Date(ts*1000); return d.getDate().toString().padStart(2,'0')+'/'+( d.getMonth()+1).toString().padStart(2,'0')+'/'+d.getFullYear()+' '+d.getHours().toString().padStart(2,'0')+':'+d.getMinutes().toString().padStart(2,'0'); })(nowSeconds);
                        $editingRow.find('td:eq(5)').text(updateDate);
                    } else {
                        settingData.name = settingName;
                        settingData.value = settingValue;
                        settingData.comment = settingComment;
                        settingData.applicationId = parseInt(appId);
                        settingData.applicationName = appName;
                        settingData.applicationPkg = appPkg;
                        
                        var nowMs = Date.now();
                        var nowSeconds = Math.floor(nowMs / 1000);
                        settingData.lastUpdate = nowSeconds;
                        var jsonData = JSON.stringify(settingData);
                        $dataField.val(jsonData);
                        
                        var updateDate = (function(ts){ var d=new Date(ts*1000); return d.getDate().toString().padStart(2,'0')+'/'+( d.getMonth()+1).toString().padStart(2,'0')+'/'+d.getFullYear()+' '+d.getHours().toString().padStart(2,'0')+':'+d.getMinutes().toString().padStart(2,'0'); })(settingData.lastUpdate);
                        $editingRow.find('td:eq(5)').text(updateDate);
                    }
                } catch (e) {
                    console.error('Error updating setting data:', e);
                }
            } else {
                $editingRow.find('input[name="appsetting_new_appid_' + idx + '"]').val(appId);
                $editingRow.find('input[name="appsetting_new_appname_' + idx + '"]').val(appName);
                $editingRow.find('input[name="appsetting_new_apppkg_' + idx + '"]').val(appPkg);
                $editingRow.find('input[name="appsetting_new_name_' + idx + '"]').val(settingName);
                $editingRow.find('input[name="appsetting_new_value_' + idx + '"]').val(settingValue);
                $editingRow.find('input[name="appsetting_new_comment_' + idx + '"]').val(settingComment);
            }
            
        } else {
            var $tbody = jQuery('#appsettings_table_body');
            var nextIdx = $tbody.find('tr').length;
            var nowSeconds = Math.floor(Date.now() / 1000);
            var currentDate = (function(ts){ var d=new Date(ts*1000); return d.getDate().toString().padStart(2,'0')+'/'+( d.getMonth()+1).toString().padStart(2,'0')+'/'+d.getFullYear()+' '+d.getHours().toString().padStart(2,'0')+':'+d.getMinutes().toString().padStart(2,'0'); })(nowSeconds);
            
            var $newRow = jQuery('<tr class="appsetting-row appsetting-new" style="border:1px solid #ddd;" data-idx="' + nextIdx + '">');
            
            $newRow.append('<td><small style="color:#666;">' + appPkg + '</small>' +
                '<input type="hidden" name="appsetting_new_appid_' + nextIdx + '" value="' + appId + '">' +
                '<input type="hidden" name="appsetting_new_appname_' + nextIdx + '" value="' + appName + '">' +
                '<input type="hidden" name="appsetting_new_apppkg_' + nextIdx + '" value="' + appPkg + '"></td>');
            $newRow.append('<td><strong>' + appName + '</strong></td>');
            $newRow.append('<td>' + settingName +
                '<input type="hidden" name="appsetting_new_name_' + nextIdx + '" value="' + settingName + '"></td>');
            $newRow.append('<td>' + settingValue +
                '<input type="hidden" name="appsetting_new_value_' + nextIdx + '" value="' + settingValue + '"></td>');
            $newRow.append('<td>' + settingComment +
                '<input type="hidden" name="appsetting_new_comment_' + nextIdx + '" value="' + settingComment + '">' +
                '<input type="hidden" name="appsetting_new_lastupdate_' + nextIdx + '" value="' + nowSeconds + '"></td>');
            $newRow.append('<td style="white-space:nowrap;">' + currentDate + '</td>');
            $newRow.append('<td class="action"><ul class="action">' +
                '<li class="edit"><a href="#" class="appsetting-edit-btn-new" data-idx="' + nextIdx + '" title="<?php echo addslashes(_T('Edit', 'mobile')); ?>">&nbsp;</a></li>' +
                '<li class="delete"><a href="#" class="appsetting-remove-new" data-idx="' + nextIdx + '" title="<?php echo addslashes(_T('Delete', 'mobile')); ?>">&nbsp;</a></li>' +
                '</ul></td>');
            
            $tbody.append($newRow);
            refreshAppSettings();
        }
        
        $modal.fadeOut(200, function() {
            jQuery('#appsetting_app_name').val('').prop('readonly', false);
            jQuery('#appsetting_app_id').val('');
            jQuery('#appsetting_app_pkg').val('');
            jQuery('#appsetting_name').val('');
            jQuery('#appsetting_value').val('');
            jQuery('#appsetting_comment').val('');
            appSettingSelectedApp = null;
            
            jQuery('#appsetting_modal_title').text('<?php echo addslashes(_T("Add Application Setting", "mobile")); ?>');
            jQuery('#add_appsetting_btn').text('<?php echo addslashes(_T("Add Setting", "mobile")); ?>');
            
            $modal.removeData('editing-row');
            $modal.removeData('editing-idx');
        });
    });
    
    function appsettingConfirm(message, callback) {
        var html = '<h2 class="popup-title-danger"><?php echo addslashes(_T("Confirm deletion", "mobile")); ?></h2>'
            + '<form style="text-align:center;"><p>' + message + '</p><p>'
            + '<button type="button" class="btnDanger" id="_appsettingConfirmOk"><?php echo addslashes(_T("Delete", "mobile")); ?></button>'
            + ' <button type="button" class="btnSecondary" onclick="closePopup(); return false;"><?php echo addslashes(_T("Cancel", "mobile")); ?></button>'
            + '</p></form>';
        PopupWindow(null, null, 500, _centerPlacement, html);
        document.getElementById('_appsettingConfirmOk').onclick = function() {
            closePopup();
            callback();
        };
    }

    jQuery(document).on('click', '.appsetting-delete-btn', function(e) {
        e.preventDefault();
        var idx = jQuery(this).data('idx');
        var $row = jQuery(this).closest('tr');
        var appName = $row.data('app-name');
        var settingName = $row.data('setting-name');
        
        appsettingConfirm(appName + ' — ' + settingName, function() {
            $row.find('.appsetting-remove-field').val('1');
            $row.fadeOut(300);
        });
    });
    
    jQuery(document).on('click', '.appsetting-edit-btn', function(e) {
        e.preventDefault();
        var $row = jQuery(this).closest('tr');
        var idx = $row.data('idx');
        var appId = $row.data('app-id');
        var appName = $row.data('app-name');
        var appPkg = $row.data('app-pkg');
        var settingName = $row.data('setting-name');
        var settingValue = $row.data('setting-value');
        var settingComment = $row.data('setting-comment');
        
        jQuery('#appsetting-modal').data('editing-row', $row);
        jQuery('#appsetting-modal').data('editing-idx', idx);
        
        jQuery('#appsetting_modal_title').text('<?php echo addslashes(_T("Edit Application Setting", "mobile")); ?>');
        jQuery('#add_appsetting_btn').text('<?php echo addslashes(_T("Save Changes", "mobile")); ?>');
        
        jQuery('#appsetting_app_name').val(appName);
        jQuery('#appsetting_app_id').val(appId);
        jQuery('#appsetting_app_pkg').val(appPkg);
        jQuery('#appsetting_name').val(settingName);
        jQuery('#appsetting_value').val(settingValue);
        jQuery('#appsetting_comment').val(settingComment);
        appSettingSelectedApp = { id: appId, name: appName, pkg: appPkg };
        
        jQuery('#appsetting-modal').fadeIn(200);
    });
    
    jQuery(document).on('click', '.appsetting-edit-btn-new', function(e) {
        e.preventDefault();
        var $row = jQuery(this).closest('tr');
        var idx = jQuery(this).data('idx');
        
        var appId = $row.find('input[name="appsetting_new_appid_' + idx + '"]').val();
        var appName = $row.find('input[name="appsetting_new_appname_' + idx + '"]').val();
        var appPkg = $row.find('input[name="appsetting_new_apppkg_' + idx + '"]').val();
        var settingName = $row.find('input[name="appsetting_new_name_' + idx + '"]').val();
        var settingValue = $row.find('input[name="appsetting_new_value_' + idx + '"]').val();
        var settingComment = $row.find('input[name="appsetting_new_comment_' + idx + '"]').val();
        
        jQuery('#appsetting-modal').data('editing-row', $row);
        jQuery('#appsetting-modal').data('editing-idx', idx);
        
        jQuery('#appsetting_modal_title').text('<?php echo addslashes(_T("Edit Application Setting", "mobile")); ?>');
        jQuery('#add_appsetting_btn').text('<?php echo addslashes(_T("Save Changes", "mobile")); ?>');
        
        jQuery('#appsetting_app_name').val(appName);
        jQuery('#appsetting_app_id').val(appId);
        jQuery('#appsetting_app_pkg').val(appPkg);
        jQuery('#appsetting_name').val(settingName);
        jQuery('#appsetting_value').val(settingValue);
        jQuery('#appsetting_comment').val(settingComment);
        appSettingSelectedApp = { id: appId, name: appName, pkg: appPkg };
        
        jQuery('#appsetting-modal').fadeIn(200);
    });
    
    jQuery(document).on('click', '.appsetting-remove-new', function(e) {
        e.preventDefault();
        var $row = jQuery(this).closest('tr');
        var idx = jQuery(this).data('idx');
        var appName = $row.find('input[name="appsetting_new_appname_' + idx + '"]').val();
        var settingName = $row.find('input[name="appsetting_new_name_' + idx + '"]').val();
        
        appsettingConfirm(appName + ' — ' + settingName, function() {
            $row.remove();
            refreshAppSettings();
        });
    });

    function refreshAppSettings() {
        var query = (jQuery('#appsetting_search_filter').val() || '').toLowerCase();
        var column = jQuery('#appsetting_column_filter').val() || 'all';
        var $tbody = jQuery('#tab-table-appsettings-results tbody');
        var $rows = $tbody.find('tr.appsetting-row');
        $tbody.find('tr.empty-state-row').remove();
        if (query === '') {
            $rows.show();
        } else {
            $rows.each(function() {
                var $row = jQuery(this);
                var packageId = $row.find('td:eq(0)').text().toLowerCase();
                var appName   = $row.find('td:eq(1)').text().toLowerCase();
                var attribute = $row.find('td:eq(2)').text().toLowerCase();
                var value     = $row.find('td:eq(3)').text().toLowerCase();
                var comment   = $row.find('td:eq(4)').text().toLowerCase();
                var match = false;
                if (column === 'all') {
                    match = packageId.indexOf(query) !== -1 || appName.indexOf(query) !== -1 ||
                            attribute.indexOf(query) !== -1 || value.indexOf(query) !== -1 ||
                            comment.indexOf(query) !== -1;
                } else if (column === 'pkg')       { match = packageId.indexOf(query) !== -1; }
                  else if (column === 'appname')   { match = appName.indexOf(query) !== -1; }
                  else if (column === 'attribute') { match = attribute.indexOf(query) !== -1; }
                  else if (column === 'value')     { match = value.indexOf(query) !== -1; }
                  else if (column === 'comment')   { match = comment.indexOf(query) !== -1; }
                $row.toggle(match);
            });
        }
        var visible = (query === '') ? $rows.length : $rows.filter(':visible').length;
        if (visible === 0) {
            var colCount = jQuery('#tab-table-appsettings-results thead tr th').length || 7;
            var emptyMsg = query
                ? '<?php echo addslashes(_T("No settings match your search", "mobile")); ?>'
                : '<?php echo addslashes(_T("No application settings in this configuration", "mobile")); ?>';
            $tbody.append('<tr class="empty-state-row"><td colspan="' + colCount + '" style="text-align:center;color:#888;padding:20px;font-style:italic;">' + emptyMsg + '</td></tr>');
        }
    }
    jQuery('#appsetting_search_filter').on('input', refreshAppSettings);
    jQuery('#appsetting_column_filter').on('change', refreshAppSettings);
    refreshAppSettings();

    jQuery('input[data-color-picker="true"]').each(function() {
        var $textInput = jQuery(this);
        var $wrapper = $textInput.closest('span');
        
        $wrapper.css('position', 'relative').css('display', 'inline-block');
        
        var $colorPicker = jQuery('<input type="color" style="position: absolute; right: 2px; top: 50%; transform: translateY(-50%); width: 30px; height: 25px; border: none; cursor: pointer; padding: 0;">');
        
        if ($textInput.val()) {
            $colorPicker.val($textInput.val());
        }
        
        $colorPicker.on('input', function() {
            $textInput.val(this.value);
        });
        
        $textInput.on('input', function() {
            var val = this.value;
            if (/^#[0-9A-Fa-f]{6}$/.test(val)) {
                $colorPicker.val(val);
            }
        });
        
        $wrapper.append($colorPicker);
    });

    var filePageSize = 10;
    var fileCurrentPage = 1;
    var $fileTableBody = jQuery('#tab-files #file_table_body');
    var $fileAllRows = null;

    function captureOriginalFileRows() {
        $fileAllRows = [];
        jQuery('#tab-table-files-results tbody tr').each(function() {
            $fileAllRows.push(jQuery(this).clone());
        });
    }

    function updateFilesPagination(totalPages, total) {
        var $p = jQuery('#files-pagination');
        if (!$p.length) { return; }
        var prevDisabled = (fileCurrentPage <= 1) ? 'disabled' : '';
        var nextDisabled = (fileCurrentPage >= totalPages) ? 'disabled' : '';
        var html = '';
        html += '<div style="display:flex; align-items:center; gap:10px;">';
        html += '<button type="button" class="btn btn-default" id="files-prev" ' + prevDisabled + '>&laquo;</button>';
        html += '<span>Page ' + fileCurrentPage + ' / ' + totalPages + ' (' + total + ' files)</span>';
        html += '<button type="button" class="btn btn-default" id="files-next" ' + nextDisabled + '>&raquo;</button>';
        html += '</div>';
        $p.html(html);
        jQuery('#files-prev').off('click').on('click', function() {
            if (fileCurrentPage > 1) { fileCurrentPage -= 1; renderFilesPage(); }
        });
        jQuery('#files-next').off('click').on('click', function() {
            if (fileCurrentPage < totalPages) { fileCurrentPage += 1; renderFilesPage(); }
        });
    }

    function renderFilesPage() {
        if (!$fileTableBody.length || !$fileAllRows) { return; }
        var search = (jQuery('#file_search_filter').val() || '').toLowerCase();
        var fileColumn = jQuery('#file_column_filter').val() || 'all';
        
        var visibleRows = [];
        
        for (var i = 0; i < $fileAllRows.length; i++) {
            var $r = jQuery($fileAllRows[i]);
            var fileName = ($r.data('fileName') || '').toString().toLowerCase();
            var fileDesc = ($r.data('fileDesc') || '').toString().toLowerCase();
            var filePath = ($r.data('filePath') || '').toString().toLowerCase();
            
            // Apply search filter
            if (search) {
                var colMatch = false;
                if (fileColumn === 'all')  { colMatch = fileName.indexOf(search) !== -1 || fileDesc.indexOf(search) !== -1 || filePath.indexOf(search) !== -1; }
                else if (fileColumn === 'name') { colMatch = fileName.indexOf(search) !== -1; }
                else if (fileColumn === 'desc') { colMatch = fileDesc.indexOf(search) !== -1; }
                else if (fileColumn === 'path') { colMatch = filePath.indexOf(search) !== -1; }
                if (!colMatch) { continue; }
            }
            
            visibleRows.push($r);
        }
        
        var total = visibleRows.length;
        var totalPages = Math.max(1, Math.ceil(total / filePageSize));
        if (fileCurrentPage > totalPages) { fileCurrentPage = totalPages; }
        var start = (fileCurrentPage - 1) * filePageSize;
        var end = start + filePageSize;
        
        $fileTableBody.empty();
        if (total === 0) {
            var colCount = jQuery('#tab-table-files-results thead tr th').length || 5;
            var emptyMsg = search
                ? '<?php echo addslashes(_T("No files match your search", "mobile")); ?>'
                : '<?php echo addslashes(_T("No files in this configuration", "mobile")); ?>';
            $fileTableBody.append('<tr class="empty-state-row"><td colspan="' + colCount + '" style="text-align:center;color:#888;padding:20px;font-style:italic;">' + emptyMsg + '</td></tr>');
        } else {
            for (var i = start; i < end && i < visibleRows.length; i++) {
                var $clone = visibleRows[i].clone();
                $clone.attr('style', 'border: 1px solid #ddd;');
                $clone.appendTo($fileTableBody);
            }
        }
        updateFilesPagination(totalPages, total);
    }

    function refreshFiles() {
        $fileTableBody = jQuery('#tab-files #file_table_body');
        fileCurrentPage = 1;
        renderFilesPage();
    }

    jQuery('#file_search_filter').on('input', function() { refreshFiles(); });
    jQuery('#file_column_filter').on('change', function() { refreshFiles(); });

    setTimeout(function() {
        captureOriginalFileRows();
        renderFilesPage();
    }, 150);
});
</script>