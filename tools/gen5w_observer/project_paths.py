"""Project both models into one approximate flat road frame, offline only."""
import numpy as np

# Image fractions for optical centre, horizon and focal length, then height in m.
CAMERAS = {"korea.webm": (.505, .578, .55, 1.35),
           "bolide.webm": (.535, .565, .53, 1.35),
           "rain.webm": (.5, .56, .54, 1.35)}
X = 192*(np.arange(33)/32)**2


def paths(row, old):
  if row.shape != (6524 if old else 2580,) or not np.isfinite(row).all():
    raise ValueError("layout")
  if old:
    candidates = row[:4955].reshape(5,991)
    plan = candidates[np.argmax(candidates[:,-1]),:495].reshape(33,15)
    lanes = row[4955:5219]
  else:
    plan = row[917:1412].reshape(33,15)
    lanes = row[:264]
  near = lanes.reshape(4,33,2)[1:3,:,0]
  return [np.column_stack([X,y]) for y in near]+[plan[:,:2]]


def project(points, camera, w, h):
  cx, horizon, f, height = camera
  x,y = points.T
  valid = np.isfinite(x+y) & (x>=3.5) & (x<=55)
  return np.column_stack([w*cx+w*f*y[valid]/x[valid],h*horizon+w*f*height/x[valid]])


def lateral_at_row(points, row, camera, w, h):
  cx, horizon, f, height = camera
  if row <= h*horizon:
    raise ValueError("above horizon")
  distance = w*f*height/(row-h*horizon)
  if not points[0,0] <= distance <= points[-1,0]:
    raise ValueError("out of range")
  return w*cx+w*f*np.interp(distance,points[:,0],points[:,1])/distance
