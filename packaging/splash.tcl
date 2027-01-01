# Shown when the app is opened, not when another program runs it for its answers (LDraw Part Studio:
# tex2ldraw.exe cli ...): only then is there an output to write to. Asked before anything else, since
# the first channel Tcl opens takes the place of an output that is missing.
set asked [expr {![catch {chan configure stdout}]}]
# -- PyInstaller's own splash script goes here (tex2ldraw.spec) --
# Plays the frames in splash.png, which
# make_splash.py draws. The sizes are the ones there: the card, the frames' side and place, how many, in a row.
set card_w 520; set card_h 340; set side 208; set at_x 156; set at_y 26; set frames 110; set cols 10
image create photo card -width $card_w -height $card_h
card copy splash_image -from 0 0 $card_w $card_h
.root.canvas delete all
.root.canvas configure -width $card_w -height $card_h
.root.canvas create image 0 0 -anchor nw -image card
# it was put in the middle by the size of the whole picture
set x_position [expr {$x_position + ($image_width - $card_w) / 2}]
set y_position [expr {$y_position + ($image_height - $card_h) / 2}]
wm geometry . ${card_w}x${card_h}+${x_position}+${y_position}
proc play {n} {
    global side at_x at_y frames cols card_h
    set x [expr {$n % $cols * $side}]
    set y [expr {$card_h + $n / $cols * $side}]
    card copy splash_image -from $x $y [expr {$x + $side}] [expr {$y + $side}] -to $at_x $at_y
    after 40 [list play [expr {($n + 1) % $frames}]]
}
if {$asked} {wm withdraw .} else {play 0}
