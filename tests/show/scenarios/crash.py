# The program of the show dies: LibreOffice shows the preview, the show goes on
start()
go(1)
box = objects(1)[0]
key('next', 1.5)
key('next')
kill_viewers()
wait(2)
expect(shot('program-killed'), box, 0, 'the preview takes the place of the object')
key('next', 2.5)
check('the show goes on', slide() == 2, slide())
