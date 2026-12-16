# HTML cannot reach the network, files and other addresses
start()
go(2, pause=4)
box = objects(2)[0]
seen = shot('plain-html').colour(*box.at(400, 440))
check('plain HTML cannot get out of its frame', near(seen, PROBE_BLOCKED, 12), 'red: something has passed' if near(seen, PROBE_PASSED, 12) else seen)
seen = shot('address').colour(*box.at(750, 40))
check('HTML gets the language of the document and knows that it is on a slide', near(seen, PROBE_ADDRESS, 12), seen)
key('next', 2.5)
check('HTML without steps is one step', slide() == 3, slide())
go(5, pause=3)
box = objects(5)[0]
seen = shot('navigation').colour(*box.at(400, 400))
# WebKitGTK leaves the frame as it was, WebView2 puts its error page there: both do not open the address
check('HTML cannot open another address in its frame', not near(seen, PROBE_PASSED, 12), seen)
