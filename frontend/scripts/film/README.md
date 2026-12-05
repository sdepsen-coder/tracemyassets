# Home page film assets

The home page film (`src/components/story`) is drawn from still frames in
`public/media/film`. These scripts made them from the two source clips
(`landing2.mp4`, 15 s, and `Landing1.mp4`, 5 s; not in git, keep them
outside `public/`). Both need Python with `opencv-python` and `numpy`.

1. Splice the clips and export the frames, the backdrop plate and the
   phone crops:

       python build_film.py landing2.mp4 Landing1.mp4 ../../public/media/film 60 62

   The last two numbers are the WebP quality for desktop and phone frames.

2. Fit the film cube's pose in frame 0 and cut its faces as textures:

       python cube_pose.py landing2.mp4 ../../public/media/film

   It prints the values for `CUBE_FIT` in `src/components/story/film.ts`
   (centre, focal, edge, matrix3d). Paste them there if the clip changes.

`build_film.py` also writes `cube-face.webp`, which the page no longer
uses; delete it.
