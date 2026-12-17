<?php
/*
 * (c) 2015-2020 siveo, http://www.siveo.net/
 *
 * $Id$
 *
 * This file is part of Management Console (MMC).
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
 *
 * file deployquick.php
*/

require_once("modules/xmppmaster/includes/xmlrpc.php");

$p = new PageGenerator(_T("Detail Actions", 'glpi'));
$p->display();
if(isset($_GET['jid']))
{
  $jid = $_GET['jid'];
  $agenttype = '';
  if(isset($_GET['agenttype']))
    $agenttype= htmlentities($_GET['agenttype']);
  echo '<table>';
  echo '<tr>';
    echo '<th>Reboot</th>';
    echo '<th>Console</th>';
  echo '</tr>';

  echo '<tr>';
  echo '<td id="reboot" align="center"><img src="img/actions/restart.svg" height="70" width="70"></td>';
  echo '<td id="console" align="center"><a href="'.urlStrRedirect("xmppmaster/xmppmaster/consolexmpp", ['jid'=>$jid, 'agenttype'=>$agenttype,'information'=>'agentinfos']).'"><img src="img/actions/console.svg" height="70" width="70"></a></td>';
  echo '</tr>';
  echo '</table>';
  $qalist = xmlrpc_get_qa_for_relays($_SESSION['login']);

  echo '<form action="'.urlStrRedirect("xmppmaster/xmppmaster/qalaunched").'" method="post">';
  echo '<select name="qa_relay_id">';
  foreach($qalist as $qa){
    echo '<option value="'.$qa['id'].'" >'.$qa['description'].'</option>';
  }
  echo '</select>';
  echo '<input type="hidden" name="jid" value="'.htmlspecialchars($jid, ENT_QUOTES, 'UTF-8').'"/>';
  echo '<input type="hidden" name="launch_relay_qa" value="'.htmlspecialchars($jid, ENT_QUOTES, 'UTF-8').'"/>';
  echo '<input id="buttoncmd" class="btn btn-primary" type="submit" value="Send custom command">';
  echo '</form>';
}

?>

<script>
var datas = <?php echo json_encode($_GET, JSON_HEX_TAG | JSON_HEX_AMP | JSON_HEX_APOS | JSON_HEX_QUOT); ?>;
datas.auth_token = <? echo json_encode($_SESSION['auth_token'] ?? ''); ?>;
jQuery('#reboot').on('click', function(){

    jQuery.post( "modules/xmppmaster/xmppmaster/actionrestart.php", datas )
        .done(function( data ) {
            alert( "reboot : " + datas['jid'] , "" , "alert-info" );
        })
})
</script>
