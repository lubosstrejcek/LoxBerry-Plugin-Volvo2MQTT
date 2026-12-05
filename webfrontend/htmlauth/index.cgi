#!/usr/bin/perl
# Volvo2MQTT – settings, Volvo ID sign-in and status page (LoxBerry plugin)
use strict;
use warnings;
use utf8;
use CGI;
use JSON;
use IPC::Open3;
use LoxBerry::System;
use LoxBerry::Web;

my $cgi     = CGI->new;
my $cfgfile = "$lbpconfigdir/volvo2mqtt.json";
my $tokfile = "$lbpconfigdir/tokens.json";
my $state   = "$lbpdatadir/state.json";
my $logfile = "$lbplogdir/volvo2mqtt.log";
my $daemon  = "$lbpbindir/volvo2mqtt.py";
my $lang    = lblanguage() || 'en';
$lang = 'en' unless $lang =~ /^(de|cs)$/;

my %T = (
  en => { settings => 'Settings', enabled => 'Enabled', apikey => 'VCC API key', cid => 'Client ID', csec => 'Client secret',
          keep => 'leave empty to keep the stored value', set => 'stored', none => 'not set', vin => 'VIN',
          vin_hint => '17 characters, e.g. from the registration certificate or the Volvo Cars app',
          redirect => 'Redirect URI', redirect_hint => 'must be registered for your app on developer.volvocars.com',
          useloc => 'Read location', useloc_hint => 'Location API (scope location:read) – for at_home; needs a new sign-in after switching on',
          home => 'Home position', home_hint => 'latitude, longitude (decimal degrees) and radius in m', sethome => 'Use the car\'s current position as home',
          homeset => 'Home position set from the car\'s current position.', nopos => 'No car position known yet.',
          needscope => 'Location is switched on but the sign-in does not allow it yet – sign in again.',
          interval => 'Poll interval (s)', topic => 'MQTT base topic', loglevel => 'Log level', save => 'Save',
          saved => 'Saved. The service picks up the change within a few seconds.',
          signin => 'Volvo ID sign-in', signed => 'Signed in', notsigned => 'Not signed in',
          daysleft => 'stays valid for %d more days without use (renewed automatically while the plugin runs)',
          start => 'Start sign-in', step1 => '1. Open the Volvo ID sign-in, log in and allow access:',
          open => 'Open Volvo ID sign-in', step2 => '2. Volvo then shows a page with an address. Copy the whole address and paste it here right away (the code is valid only for about a minute):',
          finish => 'Finish sign-in', needcreds => 'Fill in and save VCC API key, client ID and client secret first.',
          status => 'Status', last => 'Last poll', ok => 'OK', err => 'Error', mqtt => 'MQTT', values => 'Published values',
          nostate => 'No data yet.', log => 'Log (last 40 lines)',
          help => 'Topics are published retained under the base topic and relayed to the Miniserver by the MQTT Gateway (subscription volvo/#).' },
  de => { settings => 'Einstellungen', enabled => 'Aktiv', apikey => 'VCC API-Key', cid => 'Client-ID', csec => 'Client-Secret',
          keep => 'leer lassen = gespeicherter Wert bleibt', set => 'gespeichert', none => 'nicht gesetzt', vin => 'FIN (VIN)',
          vin_hint => '17 Zeichen, z. B. aus dem Fahrzeugschein oder der Volvo Cars App',
          redirect => 'Redirect-URI', redirect_hint => 'muss für deine App auf developer.volvocars.com eingetragen sein',
          useloc => 'Standort lesen', useloc_hint => 'Location API (Scope location:read) – für at_home; nach dem Einschalten neu anmelden',
          home => 'Zuhause-Position', home_hint => 'Breite, Länge (Dezimalgrad) und Radius in m', sethome => 'Aktuelle Position des Autos als Zuhause übernehmen',
          homeset => 'Zuhause-Position aus der aktuellen Position des Autos übernommen.', nopos => 'Noch keine Position des Autos bekannt.',
          needscope => 'Standort ist eingeschaltet, die Anmeldung erlaubt ihn aber noch nicht – neu anmelden.',
          interval => 'Abfrageintervall (s)', topic => 'MQTT Basis-Topic', loglevel => 'Loglevel', save => 'Speichern',
          saved => 'Gespeichert. Der Dienst übernimmt die Änderung in wenigen Sekunden.',
          signin => 'Anmeldung mit Volvo ID', signed => 'Angemeldet', notsigned => 'Nicht angemeldet',
          daysleft => 'bleibt ohne Nutzung noch %d Tage gültig (wird automatisch erneuert, solange das Plugin läuft)',
          start => 'Anmeldung starten', step1 => '1. Volvo-ID-Anmeldung öffnen, einloggen und Zugriff erlauben:',
          open => 'Volvo-ID-Anmeldung öffnen', step2 => '2. Volvo zeigt danach eine Seite mit einer Adresse. Die ganze Adresse kopieren und sofort hier einfügen (der Code gilt nur etwa eine Minute):',
          finish => 'Anmeldung abschließen', needcreds => 'Zuerst VCC API-Key, Client-ID und Client-Secret eintragen und speichern.',
          status => 'Status', last => 'Letzte Abfrage', ok => 'OK', err => 'Fehler', mqtt => 'MQTT', values => 'Gesendete Werte',
          nostate => 'Noch keine Daten.', log => 'Log (letzte 40 Zeilen)',
          help => 'Die Topics werden retained unter dem Basis-Topic gesendet und vom MQTT Gateway an den Miniserver weitergegeben (Subscription volvo/#).' },
  cs => { settings => 'Nastavení', enabled => 'Zapnuto', apikey => 'VCC API klíč', cid => 'Client ID', csec => 'Client secret',
          keep => 'prázdné = ponechat uloženou hodnotu', set => 'uloženo', none => 'není nastaveno', vin => 'VIN',
          vin_hint => '17 znaků, např. z technického průkazu nebo z aplikace Volvo Cars',
          redirect => 'Redirect URI', redirect_hint => 'musí být zapsaná u tvé aplikace na developer.volvocars.com',
          useloc => 'Číst polohu', useloc_hint => 'Location API (scope location:read) – kvůli at_home; po zapnutí se znovu přihlas',
          home => 'Poloha domova', home_hint => 'zeměpisná šířka, délka (desetinné stupně) a poloměr v m', sethome => 'Použít současnou polohu auta jako domov',
          homeset => 'Poloha domova převzata ze současné polohy auta.', nopos => 'Poloha auta zatím není známá.',
          needscope => 'Čtení polohy je zapnuté, ale přihlášení ho zatím nepovoluje – přihlas se znovu.',
          interval => 'Interval dotazů (s)', topic => 'Základní MQTT topic', loglevel => 'Úroveň logu', save => 'Uložit',
          saved => 'Uloženo. Služba změnu převezme během pár sekund.',
          signin => 'Přihlášení Volvo ID', signed => 'Přihlášeno', notsigned => 'Nepřihlášeno',
          daysleft => 'bez použití platí ještě %d dní (dokud plugin běží, obnovuje se samo)',
          start => 'Začít přihlášení', step1 => '1. Otevři přihlášení Volvo ID, přihlas se a povol přístup:',
          open => 'Otevřít přihlášení Volvo ID', step2 => '2. Volvo pak ukáže stránku s adresou. Celou adresu zkopíruj a hned vlož sem (kód platí jen asi minutu):',
          finish => 'Dokončit přihlášení', needcreds => 'Nejdřív vyplň a ulož VCC API klíč, Client ID a Client secret.',
          status => 'Stav', last => 'Poslední dotaz', ok => 'OK', err => 'Chyba', mqtt => 'MQTT', values => 'Odeslané hodnoty',
          nostate => 'Zatím žádná data.', log => 'Log (posledních 40 řádků)',
          help => 'Topicy se posílají jako retained pod základním topicem a MQTT Gateway je předává do Miniserveru (odběr volvo/#).' },
);
my $t = $T{$lang};

sub esc { my $s = shift // ''; $s =~ s/&/&amp;/g; $s =~ s/</&lt;/g; $s =~ s/>/&gt;/g; $s =~ s/"/&quot;/g; return $s; }

sub read_json {
  my $f = shift;
  return {} unless -e $f;
  open(my $fh, '<:raw', $f) or return {};
  local $/; my $c = <$fh>; close $fh;
  my $d = eval { decode_json($c) };
  return $d || {};
}

# Run the daemon script with one argument, optional stdin; returns its combined output.
sub run_daemon {
  my ($arg, $input) = @_;
  my ($in, $out);
  my $pid = eval { open3($in, $out, undef, '/usr/bin/python3', $daemon, $arg) };
  return "ERROR: cannot run $daemon" unless $pid;
  print $in ($input // '');
  close $in;
  local $/; my $res = <$out> // '';
  waitpid($pid, 0);
  $res =~ s/^\s+|\s+$//g;
  return $res;
}

my $cfg = read_json($cfgfile);
my ($msg, $msgcls, $authurl) = ('', 'ok', '');
my $action = ($cgi->request_method // '') eq 'POST' ? ($cgi->param('action') // '') : '';

if ($action eq 'save') {
  my %new = %$cfg;
  $new{enabled} = $cgi->param('enabled') ? JSON::true : JSON::false;
  for my $k (qw(vcc_api_key client_id client_secret)) {
    my $v = $cgi->param($k) // ''; $v =~ s/^\s+|\s+$//g;
    $new{$k} = $v if $v ne '';
  }
  my $vin = uc($cgi->param('vin') // ''); $vin =~ s/[^A-Z0-9]//g;
  $new{vin} = $vin;
  my $ru = $cgi->param('redirect_uri') // ''; $ru =~ s/^\s+|\s+$//g;
  $new{redirect_uri} = $ru if $ru =~ m{^https?://\S+$};
  $new{use_location} = $cgi->param('use_location') ? JSON::true : JSON::false;
  for my $k (qw(home_lat home_lon)) {
    my $v = $cgi->param($k) // ''; $v =~ s/,/./; $v =~ s/[^0-9.\-]//g;
    $new{$k} = ($v =~ /^-?\d+(\.\d+)?$/) ? $v + 0 : '';
  }
  my $hr = int($cgi->param('home_radius_m') // 200); $hr = 20 if $hr < 20; $hr = 5000 if $hr > 5000;
  $new{home_radius_m} = $hr;
  my $iv = int($cgi->param('interval') // 120); $iv = 60 if $iv < 60; $iv = 3600 if $iv > 3600;
  $new{interval} = $iv;
  my $tp = $cgi->param('topic') // 'volvo'; $tp =~ s/[^A-Za-z0-9_\/-]//g; $tp = 'volvo' if $tp eq '';
  $new{topic} = $tp;
  my $ll = int($cgi->param('loglevel') // 6); $ll = 6 unless $ll =~ /^(3|4|6|7)$/;
  $new{loglevel} = $ll;
  my $tmp = "$cfgfile.tmp";
  if (open(my $fh, '>:raw', $tmp)) {
    print $fh JSON->new->pretty->canonical->encode(\%new);
    close $fh;
    chmod 0600, $tmp;
    rename $tmp, $cfgfile;
    $cfg = \%new;
    # keep the MQTT Gateway subscription in line with the topic
    if (open(my $sf, '>', "$lbpconfigdir/mqtt_subscriptions.cfg")) { print $sf "$tp/#\n"; close $sf; }
    $msg = $t->{saved};
  } else {
    ($msg, $msgcls) = ("ERROR: cannot write $cfgfile", 'bad');
  }
} elsif ($action eq 'sethome') {
  my $v = (read_json($state)->{values}) || {};
  if (($v->{latitude} // '') ne '' && ($v->{longitude} // '') ne '') {
    my %new = %$cfg; $new{home_lat} = $v->{latitude} + 0; $new{home_lon} = $v->{longitude} + 0;
    if (open(my $fh, '>:raw', "$cfgfile.tmp")) {
      print $fh JSON->new->pretty->canonical->encode(\%new); close $fh;
      chmod 0600, "$cfgfile.tmp"; rename "$cfgfile.tmp", $cfgfile; $cfg = \%new; $msg = $t->{homeset};
    }
  } else {
    ($msg, $msgcls) = ($t->{nopos}, 'bad');
  }
} elsif ($action eq 'auth') {
  my $r = run_daemon('--auth-url');
  if ($r =~ m{^(https://\S+)$}) { $authurl = $1; } else { ($msg, $msgcls) = ($r, 'bad'); }
} elsif ($action eq 'exchange') {
  my $r = run_daemon('--exchange', $cgi->param('callback') // '');
  ($msg, $msgcls) = ($r, $r =~ /^OK/ ? 'ok' : 'bad');
}

my $st  = read_json($state);
my $tok = read_json($tokfile);
my $creds = (($cfg->{vcc_api_key} // '') ne '' && ($cfg->{client_id} // '') ne '' && ($cfg->{client_secret} // '') ne '');

LoxBerry::Web::lbheader('Volvo2MQTT', 'https://github.com/lubosstrejcek/LoxBerry-Plugin-Volvo2MQTT', '');

my $lsel = sub { my ($v) = @_; return (($cfg->{loglevel} // 6) == $v) ? ' selected' : ''; };
my $stored = sub { my ($k) = @_; return (($cfg->{$k} // '') ne '') ? $t->{set} : $t->{none}; };
my $checked = ($cfg->{enabled} // 1) ? ' checked' : '';
my $secret = sub {
  my ($k, $label) = @_;
  return qq{<tr><td>$label</td><td><input type="password" name="$k" value="" autocomplete="new-password" size="44" data-role="none"> <span class="hint">(} . $stored->($k) . ' – ' . esc($t->{keep}) . qq{)</span></td></tr>\n};
};

print qq{<style>.tf td{padding:4px 8px;vertical-align:top}.tf th{text-align:left;padding:4px 8px}.ok{color:#2a7}.bad{color:#c33}.hint{color:#777;font-size:0.85em}</style>\n};
print qq{<p class="$msgcls"><b>} . esc($msg) . qq{</b></p>\n} if $msg;

# --- Volvo ID sign-in
print '<h2>' . esc($t->{signin}) . "</h2>\n";
if (($tok->{refresh_token} // '') ne '') {
  my $days = int((($tok->{refresh_expires_at} // 0) - time()) / 86400); $days = 0 if $days < 0;
  print qq{<p class="ok">} . esc($t->{signed}) . ' – ' . esc(sprintf($t->{daysleft}, $days)) . "</p>\n";
} else {
  print qq{<p class="bad">} . esc($t->{notsigned}) . "</p>\n";
}
if (($cfg->{use_location} // 1) && ($tok->{refresh_token} // '') ne '' && ($tok->{scope} // '') !~ /location:read/) {
  print '<p class="bad">' . esc($t->{needscope}) . "</p>\n";
}
if (!$creds) {
  print '<p class="hint">' . esc($t->{needcreds}) . "</p>\n";
} elsif ($authurl) {
  print '<p>' . esc($t->{step1}) . qq{ <a href="} . esc($authurl) . qq{" target="_blank" rel="noopener noreferrer"><b>} . esc($t->{open}) . qq{</b></a></p>
<form method="post" data-ajax="false"><input type="hidden" name="action" value="exchange">
<p>} . esc($t->{step2}) . qq{</p>
<textarea name="callback" rows="4" style="width:100%" data-role="none"></textarea>
<p><button type="submit" data-role="none">} . esc($t->{finish}) . qq{</button></p></form>\n};
} else {
  print qq{<form method="post" data-ajax="false"><input type="hidden" name="action" value="auth">
<button type="submit" data-role="none">} . esc($t->{start}) . qq{</button></form>\n};
}

# --- settings
print '<h2>' . esc($t->{settings}) . qq{</h2>
<form method="post" data-ajax="false"><input type="hidden" name="action" value="save">
<table class="tf">
<tr><td>$t->{enabled}</td><td><input type="checkbox" name="enabled" value="1"$checked data-role="none"></td></tr>
} . $secret->('vcc_api_key', $t->{apikey}) . $secret->('client_id', $t->{cid}) . $secret->('client_secret', $t->{csec}) . qq{
<tr><td>$t->{vin}</td><td><input type="text" name="vin" value="} . esc($cfg->{vin}) . qq{" size="20" maxlength="17" data-role="none"> <span class="hint">} . esc($t->{vin_hint}) . qq{</span></td></tr>
<tr><td>$t->{redirect}</td><td><input type="text" name="redirect_uri" value="} . esc($cfg->{redirect_uri}) . qq{" size="70" data-role="none"><br><span class="hint">} . esc($t->{redirect_hint}) . qq{</span></td></tr>
<tr><td>$t->{useloc}</td><td><input type="checkbox" name="use_location" value="1"} . (($cfg->{use_location} // 1) ? ' checked' : '') . qq{ data-role="none"> <span class="hint">} . esc($t->{useloc_hint}) . qq{</span></td></tr>
<tr><td>$t->{home}</td><td><input type="text" name="home_lat" value="} . esc($cfg->{home_lat}) . qq{" size="11" data-role="none"> <input type="text" name="home_lon" value="} . esc($cfg->{home_lon}) . qq{" size="11" data-role="none"> <input type="number" name="home_radius_m" min="20" max="5000" value="} . esc($cfg->{home_radius_m} // 200) . qq{" style="width:6em" data-role="none"> m<br><span class="hint">} . esc($t->{home_hint}) . qq{</span></td></tr>
<tr><td>$t->{interval}</td><td><input type="number" name="interval" min="60" max="3600" value="} . esc($cfg->{interval} // 120) . qq{" data-role="none"></td></tr>
<tr><td>$t->{topic}</td><td><input type="text" name="topic" value="} . esc($cfg->{topic} // 'volvo') . qq{" data-role="none"></td></tr>
<tr><td>$t->{loglevel}</td><td><select name="loglevel" data-role="none">
  <option value="3"}.$lsel->(3).qq{>3 error</option><option value="4"}.$lsel->(4).qq{>4 warning</option>
  <option value="6"}.$lsel->(6).qq{>6 info</option><option value="7"}.$lsel->(7).qq{>7 debug</option></select></td></tr>
</table>
<p><button type="submit" data-role="none">} . esc($t->{save}) . qq{</button></p>
</form>
<form method="post" data-ajax="false"><input type="hidden" name="action" value="sethome"><button type="submit" data-role="none">} . esc($t->{sethome}) . qq{</button></form>
<h2>} . esc($t->{status}) . qq{</h2>
<p class="hint">} . esc($t->{help}) . qq{</p>
};

if (!%$st) {
  print '<p>' . esc($t->{nostate}) . "</p>\n";
} else {
  my $cls = $st->{ok} ? 'ok' : 'bad';
  print qq{<table class="tf">
<tr><td>$t->{last}</td><td>} . esc($st->{time}) . qq{</td></tr>
<tr><td>Volvo Energy API</td><td class="$cls">} . ($st->{ok} ? $t->{ok} : $t->{err} . ': ' . esc($st->{error})) . qq{</td></tr>
<tr><td>$t->{mqtt}</td><td class="} . (($st->{mqtt} // '') eq 'ok' ? 'ok' : 'bad') . qq{">} . esc($st->{mqtt}) . qq{</td></tr>
</table>
<h3>} . esc($t->{values}) . qq{</h3>
<table class="tf"><tr><th>Topic</th><th>Value</th></tr>
};
  my $v = $st->{values} || {};
  my $base = esc($cfg->{topic} // 'volvo');
  for my $k (sort keys %$v) {
    print '<tr><td>' . $base . '/' . esc($k) . '</td><td>' . esc($v->{$k}) . "</td></tr>\n";
  }
  print "</table>\n";
}

print '<h2>' . esc($t->{log}) . "</h2>\n<pre style=\"font-size:0.8em;white-space:pre-wrap\">";
if (open(my $lf, '<:encoding(UTF-8)', $logfile)) {
  my @l = <$lf>; close $lf;
  @l = @l[-40 .. -1] if @l > 40;
  print esc(join('', @l));
}
print "</pre>\n";

LoxBerry::Web::lbfooter();
