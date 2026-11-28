use strict;
use warnings;
use JSON::PP qw(decode_json);
use PVE::INotify;
use PVE::Notify;

local $/;
my $event = decode_json(<STDIN>);
die "invalid certificate event\n" if ref($event) ne 'HASH'
    || ($event->{severity} // '') !~ /^(notice|warning|error)$/
    || !defined($event->{message}) || ref($event->{message})
    || length($event->{message}) > 4096;
PVE::INotify::inotify_init();
PVE::Notify::notify(
    $event->{severity}, 'homelab-certificate',
    { message => $event->{message}, fqdn => 'pve01.lab.kcd.one' },
    { type => 'homelab-certificate', hostname => 'pve' },
);
print "native-event-submitted\n";
