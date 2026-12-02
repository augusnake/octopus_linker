
from email.headerregistry import Address
import time
from typing import overload

import psycopg2
import random
import string
import array
import pandas
#import pandas


from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from itertools import chain
import pyarrow

import HandlerSQL
import GLOBAL
import Log


class PostgreDB:

  def __init__(self, iSection):
    self.database       = GLOBAL.config[iSection]['database']
    aUser               = GLOBAL.config[iSection]['user']
    aHost               = GLOBAL.config[iSection]['host']
    aPort               = int(GLOBAL.config[iSection]['port'])
    aPassword           = GLOBAL.config[iSection]['password']
    self.connector      = psycopg2.connect(database = self.database, user = aUser, host= aHost,password = aPassword, port = aPort)
    self.cursor         = self.connector.cursor()
    self.writeCount     = 0
    self.readCount      = 0
    self.processTime    = 0
    self.dryRun         = False

  def getAvgProcessTime(self) -> int:
    aCount = self.readCount + self.writeCount
    return int(self.processTime*1000 / aCount) if aCount > 0 else 0 
    

  def close(self):
    self.cursor.close()
    self.connector.close()

  def randString(self, aLength):
    return ''.join(random.choices(string.ascii_letters + string.digits, k=aLength))

  def __executeRequest(self, iQuery, aCommitNeeded = False):
    try:
      #print(iQuery)
      aTimerStart = time.time()
      self.cursor.execute(iQuery)
      if aCommitNeeded:
        self.connector.commit()
      self.processTime += time.time() - aTimerStart
    except psycopg2.Error as err:
      #if aCommitNeeded:
      self.connector.rollback()
      GLOBAL.log(Log.level.ERROR, "Query failed to POSTGRES-DB database "+ self.database)
      GLOBAL.log(Log.level.INFO , "   | > Input : \'" + iQuery    + "\'")
      GLOBAL.log(Log.level.INFO , "   +-> Error : \'" + str(err.pgerror.split("\n")[0]) + "\'")
      return { "errorCode": err.pgcode, "errorString" :err.pgerror}
    return { "errorCode": 0, "errorString" : 'none'}

  
  def __fetchAll(self, iTableName, iQuery):
    self.readCount += 1
    aQueryResponse = self.__executeRequest(iQuery)
    if aQueryResponse['errorCode'] :
      return HandlerSQL.TableError
    aTimerStart = time.time()
    aRes = self.cursor.fetchall()
    self.processTime += time.time() - aTimerStart
    aColumnInfo = self.computeColumnsInfo(self.cursor.description)
    return HandlerSQL.Table(iTableName, aColumnInfo, self.flatten(aRes))


    return aRes
      


  def flatten(self, iResultDB):
    arr = []
    for i in iResultDB:
      arr.append([r for r in i])
    return arr


  def computeColumnsInfo(self, iDescription):
    count = 0
    aColumnsName = []
    aColumnsType = []
    for i in iDescription:
      aColumnsName.append(i[0])
      #print("%s is type %s" %(i[0], i[1]))
      match i[1]:
        case 23 | 20 | 21:
          aColumnsType.append(HandlerSQL.eColumnType.INT)
        case 1042:
          aColumnsType.append(HandlerSQL.eColumnType.STRING)
        case 16:
          aColumnsType.append(HandlerSQL.eColumnType.BOOL)
        case 701:
          aColumnsType.append(HandlerSQL.eColumnType.FLOAT)
        case _:
          aColumnsType.append(HandlerSQL.eColumnType.UNKNOWN)
      count +=1
    return HandlerSQL.ColumnInfo(aColumnsName, aColumnsType)

  def fetchAllUpdate(self, iTable, iTimestamp):
    return self.fetchAll(iTable, "SELECT * FROM %s WHERE date_creation > '%s'" % (iTable, iTimestamp), True)


#  def fetchAllWhere(self, iTable, iCondition):
#    aRequest = "SELECT * FROM %s WHERE %s" % (iTable, iCondition)
#    #print(aRequest)
#    return self.fetchAll(iTable, aRequest)
  def fetchOne(self, iTableName, iQuery, iDefault):
    aMax = self.__fetchAll(iTableName, iQuery)
    if aMax == HandlerSQL.TableError:
      return iDefault
    if len(aMax[0].data) != 1:
      GLOBAL.log(Log.level.ERROR, "Query failed to POSTGRES-DB database "+ self.database)
      GLOBAL.log(Log.level.INFO , "   | > Input  : \'" + iQuery    + "\'")
      GLOBAL.log(Log.level.INFO , "   | > Output : \'" + str(aMax[0].data)    + "\'")
      GLOBAL.log(Log.level.INFO , "   +-> Error  : More than one row returned")
      raise RuntimeError("More than one row returned for fetchOne")
    if aMax[0].data[0] == None:
      return iDefault
    return aMax[0].data[0]

  def fetchMax(self, iTableName, iColumn, iDefault):
    return self.fetchOne(iTableName, 'SELECT MAX(%s) from %s' % (iColumn, iTableName), iDefault)

  def fetchAll(self, iTableName, iWhereCondition = ''):
    return self.__fetchAll(iTableName, 'SELECT * FROM %s %s' % (iTableName, iWhereCondition))

  def fetchHigher(self, iTableName, iColumnName, iValue):
    return self.fetchAll(iTableName, 'WHERE %s > %s' % (iColumnName, iValue))
  

  def formatType(self, aValueArray):
    return [i if type(i) is not str else "'"+i+"'" for i in aValueArray]

  def insert(self, iTableName:str, aKeyArray:list[str], aValueArray:list[any], iNeedCommit=True):
    aInsertString = "INSERT INTO %s(%s) VALUES (%s)" % (iTableName, ", ".join(aKeyArray), ", ".join(aValueArray))
    self.writeCount+=1
    return self.__executeRequest(aInsertString, iNeedCommit)


  def insertRow(self, iRow:HandlerSQL.Row, iNeedCommit=True):
      def f(aRow):
        return [str(iValue) 
                if iType is HandlerSQL.eColumnType.INT 
                or iType is HandlerSQL.eColumnType.BOOL
                or iType is HandlerSQL.eColumnType.FLOAT
                else "'"+str(iValue)+"'" 
                for iType, iValue in zip(aRow.columnsInfo.type, aRow.data) 
              ]
      return self.insert(iRow.tableName, iRow.columnsInfo.name, f(iRow), iNeedCommit)
  
  def insertTable(self, iTable: HandlerSQL.Table):
    if iTable.rows == None or len(iTable.rows) == 0:
      return
    for aRow in iTable:
      self.insertRow(aRow, False)
    self.connector.commit()

  #def insert(self, *args):
  #  print("plap:", args)
  #  aArgCount = [1,3,4]
  #  if len(args) not in aArgCount:
  #    raise TypeError(f"PostgreDB.insert() takes 2 or 5 positional arguments but {len(args)} were given")
