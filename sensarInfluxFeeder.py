


import os
import sys
import time
import unittest
import datetime
import calibration

from dateutil.relativedelta import relativedelta

import Log
import GLOBAL
import PostgreDB
import HandlerSQL




def printInfo(iAllTable, iIterationCount, iProcessTime):
  if (iIterationCount % 30) == 0:
    print("%6.6s |" % "count", end="")
    for tableName in iAllTable.keys():
      print("%12.12s |" % tableName, end="")
    print(' processTime')
  print("%6.6s |" % str(iIterationCount), end="")
  for tableName in iAllTable.keys():
    print("%12.12s |" % len(iAllTable[tableName]), end="")
  print('%10.4f' % iProcessTime)


def applyCalibration(iTable, iReferenceColumn, iCalibrationColumn):
  data=[]
  for aRow in iTable:
    data.append(calibration.calib(aRow[iReferenceColumn], aRow[iCalibrationColumn]))
  iTable.addColumn("gauge", HandlerSQL.eColumnType.FLOAT, data)

def getNewRows(iDB: PostgreDB.PostgreDB, iTableNameDB:str, iIdDB:str, iWH: PostgreDB.PostgreDB, iTableNameWH:str, iIdWH:str='id') -> HandlerSQL.Table:
  aTable = iDB.fetchHigher(iTableNameDB, iIdDB, iWH.fetchMax(iTableNameWH, iIdWH, 0))
  aTable.name = iTableNameWH
  return aTable

def getNewRowsFromTableName(iDB: PostgreDB.PostgreDB, iWH: PostgreDB.PostgreDB, iTableName:str) -> HandlerSQL.Table:
  return getNewRows(iDB, iTableName, 'id', iWH, iTableName, 'id')

def getNewRowsFromTable(iTable: HandlerSQL.Table, iWH: PostgreDB.PostgreDB) -> HandlerSQL.Table:
  return iTable.whereIdhigherThan(iWH.fetchMax(iTable.name, 'id', 0))


def process(iDB : PostgreDB.PostgreDB, iWH: PostgreDB.PostgreDB, iTableStr:str, iAllTable:dict):
  aTable = iDB.fetchAll(iTableStr)
  aTable.expandAll(iAllTable)
  iAllTable[iTableStr] = aTable
  iWH.insertTable(getNewRowsFromTable(iAllTable[iTableStr], iWH))

def processPartial(iDB: PostgreDB.PostgreDB, iWH: PostgreDB.PostgreDB, iTableStr:str, iAllTable:dict):
  aTable = getNewRowsFromTableName(iDB, iWH, iTableStr)
  aTable.expandAll(iAllTable)
  iAllTable[iTableStr] = aTable
  iWH.insertTable(iAllTable[iTableStr])




def updateCutterAutomaton(iDB: PostgreDB.PostgreDB, iWH: PostgreDB.PostgreDB, iAllPostgreTable):
  aInputCutter = getNewRows(iDB, 'input_cutter', 'id', iWH, "cutter_automaton", 'ic__id')
  if len(aInputCutter) == 0:
    return
  aDateTime = aInputCutter.findLowest('timestamp')
  aDateTime -= relativedelta(minutes=5)
  aInputAutomaton = iDB.fetchAll('input_automaton', "WHERE timestamp > '%s' ORDER BY timestamp DESC" % (aDateTime.isoformat()))
  if len(aInputAutomaton) == 0 or aInputAutomaton.findHighest('timestamp') < aInputCutter.findHighest('timestamp'):
    return
  aInputCutter.expandAll(iAllPostgreTable) 
  applyCalibration(aInputCutter, 'min_d', 'pc__calibration')
  aInputCutter.prefixColumns('ic__', False)
  aNewColumnValue = []
  aNewColumnValueFind= []
  for aRow in aInputCutter:
    aRefRow = aInputAutomaton.getRowByTime('timestamp', aRow['ic__timestamp'])
    if aRefRow == None:
      GLOBAL.log(Log.level.ERROR, "Unable to link input_cutter and input_automaton")
      break
    aNewColumnValue.append(aRefRow['row']['id'])
    aNewColumnValueFind.append(aRefRow['diff'])

  if None not in aNewColumnValue:
    aInputCutter.addColumn('id_automaton', HandlerSQL.eColumnType.INT, aNewColumnValue)
    aInputCutter.addColumn('ca__sec_diff', HandlerSQL.eColumnType.FLOAT, aNewColumnValueFind)

    aInputCutter.expand(aInputAutomaton, 'id_automaton', 'ia__')
    iWH.insertTable(aInputCutter)


def updateDB(iDB : PostgreDB.PostgreDB, iWH: PostgreDB.PostgreDB, iIterationCount):
  aAllPostgreTable = {}
  process(iDB, iWH, "pcb"    , aAllPostgreTable)
  process(iDB, iWH, "cutter" , aAllPostgreTable)
  process(iDB, iWH, "casing" , aAllPostgreTable)
  process(iDB, iWH, "ripper" , aAllPostgreTable)
  process(iDB, iWH, "stirrup", aAllPostgreTable)
  
  process(iDB, iWH, "placed_ripper", aAllPostgreTable)
  process(iDB, iWH, "placed_cutter" , aAllPostgreTable)

  processPartial(iDB, iWH, "input_automaton"    , aAllPostgreTable)
  processPartial(iDB, iWH, "input_maintenance"  , aAllPostgreTable)
  processPartial(iDB, iWH, "input_radio_mesure" , aAllPostgreTable)
  processPartial(iDB, iWH, "input_ripper"       , aAllPostgreTable)


  aInputCutterTable = getNewRowsFromTableName(iDB, iWH, "input_cutter")
  aInputCutterTable.expandAll(aAllPostgreTable)
  aAllPostgreTable['input_cutter'] = aInputCutterTable
  applyCalibration(aAllPostgreTable['input_cutter'], 'min_d', 'pc__calibration')
  #print(aAllPostgreTable['input_cutter'])
  iWH.insertTable(aAllPostgreTable['input_cutter'])

  updateCutterAutomaton(iDB, iWH, aAllPostgreTable)
  

def writeStats(iDB : PostgreDB.PostgreDB, iWH: PostgreDB.PostgreDB, iProcessTime, iIterationCount):

  if (iIterationCount % int(GLOBAL.config['default']['iteration_count_before_stat'])) != 0:
    return False

  def f(iVal): # Align dots in float when select
    aRes = "%.3f" % iVal
    if aRes[-1] == '0':
      aRes = aRes[:-1] + '1'
    return aRes

  aConnectionTime = iDB.connectionTime + iWH.connectionTime
  iWH.connect()
  iWH.insert('stat', 
                 ['db_read', 'db_write', 'db_process_time_ms', 
                  'wh_read', 'wh_write', 'wh_process_time_ms', 
                  'connection_time_ms', 'process_time_ms', 'iteration'],
                  [str(iDB.readCount), str(iDB.writeCount), f(iDB.processTime*1000), 
                   str(iWH.readCount), str(iWH.writeCount), f(iWH.processTime*1000), 
                   f(aConnectionTime*1000), f(iProcessTime*1000), str(iIterationCount)])
  iWH.close()

  iDB.resetStat()
  iWH.resetStat()
  return True


def loop(iDB : PostgreDB.PostgreDB, iWH: PostgreDB.PostgreDB, iIterationCount):
  iDB.connect()
  iWH.connect()
  updateDB(iDB, iWH, iIterationCount)
  iDB.close()
  iWH.close()


if __name__ == '__main__':
  if len(sys.argv) != 2:
    print("Python script take only one argument, config file path, given : %s" % ("\"".join(sys.argv)))
    exit(1)

  instanceName = os.path.splitext(os.path.basename(sys.argv[1]))[0]

  GLOBAL.initLog()
  GLOBAL.log.addFunc(Log.LogInScreen())
  GLOBAL.log(Log.level.INFO, "Initialized GLOBAL : log screen")


  if not GLOBAL.initConfig(sys.argv[1]):
    exit(2)
  GLOBAL.log(Log.level.INFO, "Initialized GLOBAL : config")
  GLOBAL.log.addFunc(Log.LogInFile(GLOBAL.config['default']['log_directory'], instanceName, 1000000))
  GLOBAL.log(Log.level.INFO, "Initialized GLOBAL : log file")


  aRunTest = False
  if aRunTest:
    suite = unittest.defaultTestLoader.discover(
      start_dir="test",
      pattern="HandlerSQL_test.py"
    )
    result = unittest.TextTestRunner().run(suite)
    if not result.wasSuccessful():
        raise SystemExit(1)
    GLOBAL.log(Log.level.INFO, "Unit test passed successfully")

  aDB = PostgreDB.PostgreDB('postgres_db')
  aWH = PostgreDB.PostgreDB('postgres_wh')

  aTimestamp = datetime.datetime.now()
  aIterationCount:int = 0
  aDuration:float = 0.0
  while not GLOBAL.config.getboolean('default','close_asap'):
    
    aChronoBegin = time.time()
    loop(aDB, aWH, aIterationCount)
    aDuration += time.time() - aChronoBegin
    if writeStats(aDB, aWH, aDuration, aIterationCount):
      aDuration = 0.0


    aIterationCount+=1
    aTimestamp += datetime.timedelta(0, int(GLOBAL.config['default']['sleep_time_second']))
    aTtNow = datetime.datetime.now()
    if(aTtNow < aTimestamp):
      aSleepTime = (aTimestamp - aTtNow)
      time.sleep(aSleepTime.seconds + aSleepTime.microseconds/1000000)

    if not GLOBAL.initConfig(sys.argv[1]):
      GLOBAL.log(Log.level.INFO, "Failed to re-initialize GLOBAL : config")
      break
